"""Phase 1: accounts, ownership, upload, summary, Q&A, export, error handling."""
from pathlib import Path

import pytest

from app import ai, main
from app.pdf_utils import PDFError, chunk_text, validate_pdf_bytes
from tests.conftest import BIO_PAGES


def test_validation_rejects_non_pdf():
    with pytest.raises(PDFError):
        validate_pdf_bytes(b"hello", "notes.txt")
    with pytest.raises(PDFError):
        validate_pdf_bytes(b"not really a pdf", "fake.pdf")
    with pytest.raises(PDFError):
        validate_pdf_bytes(b"", "empty.pdf")


def test_chunking_respects_limit():
    chunks = chunk_text(("word " * 600).strip(), max_chars=500)
    assert len(chunks) > 1 and all(len(c) <= 500 for c in chunks)


# ------------------------------------------------------------------ auth

def test_register_login_logout(client):
    r = client.post("/api/auth/register", json={"email": "Ann@Example.com", "password": "secret-pass"})
    assert r.status_code == 200 and r.json()["user"]["email"] == "ann@example.com"
    assert client.post("/api/auth/register", json={"email": "ann@example.com", "password": "secret-pass"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "bad", "password": "secret-pass"}).status_code == 400
    assert client.post("/api/auth/register", json={"email": "b@example.com", "password": "short"}).status_code == 400

    assert client.post("/api/auth/login", json={"email": "ann@example.com", "password": "nope"}).status_code == 401
    token = client.post("/api/auth/login", json={"email": "ann@example.com", "password": "secret-pass"}).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=h).json()["user"]["email"] == "ann@example.com"
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_login_throttle(client):
    client.post("/api/auth/register", json={"email": "t@example.com", "password": "password123"})
    codes = [client.post("/api/auth/login", json={"email": "t@example.com", "password": "wrong"}).status_code
             for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429


def test_requires_auth(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_documents_are_private_per_user(client, auth, upload):
    doc = upload(BIO_PAGES)
    other = client.post("/api/auth/register", json={"email": "other@example.com", "password": "password123"}).json()
    oh = {"Authorization": f"Bearer {other['token']}"}
    assert client.get("/api/documents", headers=oh).json()["documents"] == []
    for path in (f"/api/documents/{doc['id']}", f"/api/documents/{doc['id']}/pages/1",
                 f"/api/documents/{doc['id']}/messages", f"/api/documents/{doc['id']}/navigator"):
        assert client.get(path, headers=oh).status_code == 404, path
    assert client.post(f"/api/documents/{doc['id']}/ask", headers=oh,
                       json={"question": "photosynthesis?", "language": "English"}).status_code == 404
    assert client.delete(f"/api/documents/{doc['id']}", headers=oh).status_code == 404
    assert client.get(f"/api/documents/{doc['id']}", headers=auth[0]).status_code == 200


# ------------------------------------------------------------------ upload / summary / Q&A

def test_upload_rejects_invalid_and_corrupted(client, auth):
    r = client.post("/api/documents", headers=auth[0], files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 400 and "PDF" in r.json()["detail"]
    r = client.post("/api/documents", headers=auth[0], files={"file": ("a.pdf", b"%PDF-1.4 garbage", "application/pdf")})
    assert r.status_code == 400


def test_upload_blank_pdf_reports_no_text(client, auth):
    import pymupdf
    d = pymupdf.open(); d.new_page(); data = d.tobytes(); d.close()
    r = client.post("/api/documents", headers=auth[0], files={"file": ("blank.pdf", data, "application/pdf")})
    assert r.status_code == 400 and "usable text" in r.json()["detail"]


def test_full_phase1_flow(client, auth, upload):
    h = auth[0]
    doc = upload(BIO_PAGES)
    assert doc["page_count"] == 3

    s = client.post(f"/api/documents/{doc['id']}/summary", headers=h, json={"language": "English"}).json()
    assert s["summary"] == "Test summary." and s["category"] == "Report" and not s["cached"]
    assert client.post(f"/api/documents/{doc['id']}/summary", headers=h, json={"language": "English"}).json()["cached"]
    assert client.post(f"/api/documents/{doc['id']}/summary", headers=h, json={"language": "Klingon"}).status_code == 400

    a = client.post(f"/api/documents/{doc['id']}/ask", headers=h,
                    json={"question": "What is the submission deadline?", "language": "English"}).json()
    assert a["grounded"] and 1 in [x["page"] for x in a["sources"]]
    none = client.post(f"/api/documents/{doc['id']}/ask", headers=h,
                       json={"question": "quantum chromodynamics lagrangian", "language": "English"}).json()
    assert not none["grounded"] and none["sources"] == []

    md = client.get(f"/api/documents/{doc['id']}/export/summary", headers=h)
    assert md.status_code == 200 and "Test summary." in md.text
    assert len(client.get(f"/api/documents/{doc['id']}/messages", headers=h).json()["messages"]) == 4

    dash = client.get("/api/dashboard", headers=h).json()
    assert dash["stats"]["documents"] == 1 and dash["recent_questions"]

    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 200
    assert client.get(f"/api/documents/{doc['id']}", headers=h).status_code == 404


def test_long_document_gets_section_summaries(client, auth, upload, monkeypatch):
    monkeypatch.setattr(main.config, "SUMMARY_BATCH_CHARS", 300)
    from app import config
    monkeypatch.setattr(config, "SUMMARY_BATCH_CHARS", 300)
    doc = upload([f"Page {i} text about topic number {i}. " * 8 for i in range(1, 6)])
    s = client.post(f"/api/documents/{doc['id']}/summary", headers=auth[0], json={"language": "English"}).json()
    assert len(s["sections"]) >= 2 and s["sections"][0]["summary"] == "Batch summary."


def test_very_long_document_summary_covers_all_pages(client, auth, upload, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "SUMMARY_BATCH_CHARS", 400)
    monkeypatch.setattr(config, "MAX_SUMMARY_BATCHES", 3)
    doc = upload([f"Page {i} text about topic number {i}. " * 12 for i in range(1, 13)])
    s = client.post(f"/api/documents/{doc['id']}/summary", headers=auth[0], json={"language": "English"}).json()
    assert 1 < len(s["sections"]) <= 3
    assert s["sections"][0]["pages"].startswith("1")
    assert s["sections"][-1]["pages"].split("-")[-1] == "12"       # the last page is covered, nothing dropped
    assert "condensed" in s["note"]


def test_ai_failure_is_handled(client, auth, upload, monkeypatch):
    doc = upload(BIO_PAGES)

    def boom(*a, **k):
        raise ai.AIError("The AI service timed out. Please retry.")
    monkeypatch.setattr(ai, "chat", boom)
    r = client.post(f"/api/documents/{doc['id']}/summary", headers=auth[0], json={"language": "Hindi"})
    assert r.status_code == 502 and r.json()["retryable"]


def test_delete_removes_stored_file(client, auth, upload):
    before = set(Path(main.config.UPLOAD_DIR).glob("*.pdf"))
    doc = upload(BIO_PAGES)
    created = set(Path(main.config.UPLOAD_DIR).glob("*.pdf")) - before
    assert len(created) == 1
    client.delete(f"/api/documents/{doc['id']}", headers=auth[0])
    assert not created & set(Path(main.config.UPLOAD_DIR).glob("*.pdf"))


def test_placeholder_api_key_counts_as_not_configured(monkeypatch):
    """The untouched .env.example key must not make the app think AI is configured."""
    import importlib
    from app import config
    try:
        monkeypatch.setenv("AI_API_KEY", "your-key-here")
        assert importlib.reload(config).AI_API_KEY == ""
        monkeypatch.setenv("AI_API_KEY", "sk-real-looking-key")
        assert importlib.reload(config).AI_API_KEY == "sk-real-looking-key"
    finally:
        monkeypatch.undo()
        importlib.reload(config)
