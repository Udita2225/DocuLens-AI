"""Phases 2-5: learning features, navigator, comparison, research, ActionLens, utilities."""
import io

from openpyxl import load_workbook

from app import ai, textproc
from tests.conftest import BIO_PAGES, make_pdf, make_table_pdf

LANG = {"language": "English"}


# ------------------------------------------------------------------ structure / navigator (Module 4)

def test_headings_detected_on_upload(client, auth, upload):
    doc = upload(BIO_PAGES)
    nav = client.get(f"/api/documents/{doc['id']}/navigator", headers=auth[0]).json()
    titles = [s["title"] for s in nav["sections"]]
    assert {"Introduction", "Results", "Conclusion"} <= set(titles)
    assert nav["reading_time"]["minutes"] >= 1 and nav["reading_time"]["words"] > 20
    assert nav["important_pages"] and nav["important_paragraphs"]
    assert nav["progress"]["percent"] == 0


def test_progress_bookmarks_recommend(client, auth, upload):
    h = auth[0]
    doc = upload(BIO_PAGES)
    d = doc["id"]
    p = client.post(f"/api/documents/{d}/progress", headers=h, json={"page": 1}).json()
    assert p["percent"] == 33
    p = client.post(f"/api/documents/{d}/progress", headers=h, json={"page": 3}).json()
    assert p["pages_read"] == 2 and p["last_page"] == 3 and p["percent"] == 67
    assert client.post(f"/api/documents/{d}/progress", headers=h, json={"page": 99}).status_code == 400

    b = client.post(f"/api/documents/{d}/bookmarks", headers=h, json={"page": 2, "note": "key result"}).json()
    assert client.post(f"/api/documents/{d}/bookmarks", headers=h, json={"page": 2, "note": "updated"}).json()["id"] == b["id"]
    assert client.post(f"/api/documents/{d}/bookmarks", headers=h, json={"page": 50}).status_code == 400
    lst = client.get("/api/bookmarks", headers=h, params={"document_id": d}).json()["bookmarks"]
    assert len(lst) == 1 and lst[0]["note"] == "updated" and lst[0]["page_number"] == 2
    assert client.delete(f"/api/bookmarks/{b['id']}", headers=h).status_code == 200
    assert client.delete(f"/api/bookmarks/{b['id']}", headers=h).status_code == 404

    rec = client.post(f"/api/documents/{d}/recommend", headers=h, json={"goal": "late work penalty"}).json()
    assert rec["recommendations"] and rec["recommendations"][0]["page"] == 2


# ------------------------------------------------------------------ glossary / vocabulary (Module 3)

def test_glossary_explain_vocab_quiz(client, auth, upload):
    h = auth[0]
    d = upload(BIO_PAGES)["id"]
    g = client.post(f"/api/documents/{d}/glossary", headers=h, json=LANG).json()
    terms = {t["term"]: t for t in g["terms"]}
    assert terms["ATP"]["expansion"] == "Adenosine triphosphate" and 2 in terms["ATP"]["pages"]
    assert client.post(f"/api/documents/{d}/glossary", headers=h, json=LANG).json()["cached"]

    ex = client.post(f"/api/documents/{d}/explain", headers=h, json={"term": "photosynthesis", "language": "Hindi"}).json()
    assert ex["in_document"] and ex["contextual_meaning"] and ex["synonyms"] == ["synthesis"] and ex["pages"]
    ex2 = client.post(f"/api/documents/{d}/explain", headers=h, json={"term": "zeitgeist", "language": "English"}).json()
    assert not ex2["in_document"] and ex2["contextual_meaning"] is None

    assert client.post("/api/vocab/quiz", headers=h, json={"count": 3, "language": "English"}).status_code == 400
    v = client.post("/api/vocab", headers=h, json={"term": "ATP", "meaning": "Energy molecule", "document_id": d}).json()
    client.post("/api/vocab", headers=h, json={"term": "ATP", "meaning": "Energy molecule v2", "document_id": d})
    lst = client.get("/api/vocab", headers=h).json()["terms"]
    assert len(lst) == 1 and lst[0]["meaning"] == "Energy molecule v2" and lst[0]["filename"] == "doc.pdf"
    quiz = client.post("/api/vocab/quiz", headers=h, json={"count": 5, "language": "English"}).json()
    assert len(quiz["questions"]) == 1 and quiz["questions"][0]["answer_index"] == 1   # invalid question filtered

    other = client.post("/api/auth/register", json={"email": "vocab-other@example.com", "password": "password123"}).json()
    oh = {"Authorization": f"Bearer {other['token']}"}
    assert client.get("/api/vocab", headers=oh).json()["terms"] == []
    assert client.delete(f"/api/vocab/{v['id']}", headers=oh).status_code == 404
    assert client.delete(f"/api/vocab/{v['id']}", headers=h).status_code == 200


# ------------------------------------------------------------------ comparison (Module 5)

def test_compare_documents(client, auth, upload):
    h = auth[0]
    a = upload([[("h", "Introduction"),
                 ("p", "The submission deadline is 30 November 2026. Students must submit 3 reports. "
                       "The fee is $50 for all students.")],
                [("h", "Rules"), ("p", "Late work is not accepted without approval.")]], "a.pdf")["id"]
    b = upload([[("h", "Introduction"),
                 ("p", "The submission deadline is 15 December 2026. Students must submit 5 reports. "
                       "The fee is $50 for all students.")],
                [("h", "Appendix"), ("p", "Extra material is provided in this new appendix section.")]], "b.pdf")["id"]
    r = client.post("/api/compare", headers=h, json={"document_ids": [a, b], "language": "English"})
    assert r.status_code == 200, r.text
    res = r.json()
    c = res["comparisons"][0]
    assert 0 < c["similarity"] < 1
    nums = [n["numeric"] for n in c["numeric_changes"]]
    assert any("30 november 2026" in n["before"] and "15 december 2026" in n["after"] for n in nums)
    assert any("3" in n["before"] and "5" in n["after"] for n in nums)
    assert c["requirement_changes"]
    assert {s["title"] for s in c["sections_added"]} == {"Appendix"}
    assert {s["title"] for s in c["sections_removed"]} == {"Rules"}
    assert c["removed"] and c["removed"][0]["page"] == 2 and c["added"]
    assert res["ai"]["conclusion_comparison"] == "Same conclusion."
    assert client.get(f"/api/comparisons/{res['id']}", headers=h).json()["base"]["id"] == a
    assert client.get("/api/comparisons", headers=h).json()["comparisons"]

    assert client.post("/api/compare", headers=h, json={"document_ids": [a, a], "language": "English"}).status_code == 400
    assert client.post("/api/compare", headers=h, json={"document_ids": [a], "language": "English"}).status_code == 422


def test_compare_still_works_when_ai_down(client, auth, upload, monkeypatch):
    h = auth[0]
    a = upload(["Alpha beta gamma delta epsilon. The limit is 10 units per order."])["id"]
    b = upload(["Alpha beta gamma delta epsilon. The limit is 20 units per order."])["id"]

    def boom(*args, **kw):
        raise ai.AIError("The AI service timed out. Please retry.")
    monkeypatch.setattr(ai, "chat", boom)
    res = client.post("/api/compare", headers=h, json={"document_ids": [a, b], "language": "English"}).json()
    assert res["ai"] is None and "timed out" in res["ai_error"]
    assert res["comparisons"][0]["numeric_changes"]


def test_compare_other_users_document_is_404(client, auth, upload):
    a = upload(BIO_PAGES)["id"]
    other = client.post("/api/auth/register", json={"email": "cmp-other@example.com", "password": "password123"}).json()
    oh = {"Authorization": f"Bearer {other['token']}"}
    mine = client.post("/api/documents", headers=oh, files={"file": ("m.pdf", make_pdf(["Some text here for me."]), "application/pdf")}).json()["id"]
    assert client.post("/api/compare", headers=oh, json={"document_ids": [mine, a], "language": "English"}).status_code == 404


# ------------------------------------------------------------------ research (Module 6)

PAPER_1 = [
    [("h", "Abstract"), ("p", "We study X using a survey. Results show improvement.")],
    [("h", "Methodology"), ("p", "A survey of 200 participants was conducted across three cities.")],
    [("h", "References"),
     ("p", "[1] Smith, J. (2019). Deep learning for documents. Journal of AI Research, 12(3), 45-67.\n"
           "[2] Rao, P. (2021). Survey methods in education. Educational Review, 8(1), 1-20.")],
]
PAPER_2 = [
    [("h", "Abstract"), ("p", "We study Y using an experiment.")],
    [("h", "Results"), ("p", "The experiment yields strong gains over the baseline in all trials.")],
    [("h", "References"),
     ("p", "[1] Lee, K. (2020). Transformers at scale. Proceedings of NLP, 1-10.\n"
           "[2] Smith, J. (2019). Deep learning for documents. Journal of AI Research, 12(3), 45-67.")],
]


def test_reference_extraction_unit():
    refs = textproc.extract_references([(1, "Intro text.\n\nReferences\n[1] A. Author. First paper title here. 2020.\n"
                                            "[2] B. Writer. Second paper title here that wraps\nonto a new line. 2021.")])
    assert len(refs) == 2 and "wraps onto a new line" in refs[1]["text"]
    apa = textproc.extract_references([(1, "References\nSmith, J. (2019). Title one goes here. Journal.\n"
                                           "Jones, K. (2020). Title two goes here. Journal.")])
    assert len(apa) == 2
    assert textproc.extract_references([(1, "No reference section here.")]) == []


def test_research_analysis_and_compare(client, auth, upload):
    h = auth[0]
    p1 = upload(PAPER_1, "p1.pdf")["id"]
    p2 = upload(PAPER_2, "p2.pdf")["id"]
    r = client.post(f"/api/documents/{p1}/research", headers=h, json=LANG).json()
    assert r["research_problem"] == "Problem X" and r["research_gaps_stated"] == ["no long-term data"]
    assert r["suggested_questions"] == ["What about X?"]
    assert {s["section"] for s in r["structure"]} >= {"Abstract", "Methodology", "References"}
    assert len(r["references"]) == 2 and "Smith" in r["references"][0]["text"]
    assert client.post(f"/api/documents/{p1}/research", headers=h, json=LANG).json()["cached"]

    c = client.post("/api/research/compare", headers=h, json={"document_ids": [p1, p2], "language": "English"}).json()
    assert c["comparison"]["similarities"] == ["both empirical"]
    assert len(c["matching_references"]) == 1 and "Smith" in c["matching_references"][0]["reference"]
    assert {p["id"] for p in c["papers"]} == {p1, p2}


# ------------------------------------------------------------------ ActionLens & utilities (Module 7)

def test_actionlens(client, auth, upload):
    h = auth[0]
    d = upload(BIO_PAGES)["id"]
    a = client.post(f"/api/documents/{d}/actions", headers=h, json=LANG).json()
    assert a["deadlines"][0]["date"] == "30 November 2026" and a["deadlines"][0]["page"] == 1
    assert a["requirements"] and a["checklist"] and a["unclear_or_missing"] == ["Submission format not stated"]
    assert a["action_plan"][0]["priority"] == "high" and not a["empty"]
    assert client.post(f"/api/documents/{d}/actions", headers=h, json=LANG).json()["cached"]


def test_actionlens_empty_document(client, auth, upload, monkeypatch):
    real = ai.chat
    monkeypatch.setattr(ai, "chat", lambda m, **k: '{"deadlines": [], "requirements": [], "checklist": []}'
                        if "TASK: actions" in m[-1]["content"] else real(m, **k))
    d = upload(["Just some descriptive prose about a quiet lake in autumn."])["id"]
    a = client.post(f"/api/documents/{d}/actions", headers=auth[0], json=LANG).json()
    assert a["empty"] and a["action_plan"] == []


def test_table_export(client, auth):
    h = auth[0]
    d = client.post("/api/documents", headers=h, files={"file": ("t.pdf", make_table_pdf(), "application/pdf")}).json()["id"]
    r = client.get(f"/api/documents/{d}/tables/export", headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows[0] == ["Item", "Qty", "Price"] and rows[2] == ["Book", "2", "120"]


def test_table_export_none_found(client, auth, upload):
    d = upload(BIO_PAGES)["id"]
    r = client.get(f"/api/documents/{d}/tables/export", headers=auth[0])
    assert r.status_code == 404 and "No tables" in r.json()["detail"]


def test_translate(client, auth, upload):
    h = auth[0]
    d = upload(BIO_PAGES)["id"]
    r = client.post(f"/api/documents/{d}/translate", headers=h, json={"language": "Hindi", "start_page": 1, "end_page": 2}).json()
    assert [p["page"] for p in r["pages"]] == [1, 2] and r["pages"][0]["translation"] == "अनुवादित पाठ"
    bad = [{"start_page": 2, "end_page": 1}, {"start_page": 1, "end_page": 9}, {"start_page": 1, "end_page": 8}]
    for body in bad:
        assert client.post(f"/api/documents/{d}/translate", headers=h, json={"language": "Hindi", **body}).status_code == 400


def test_multi_document_qa(client, auth, upload):
    h = auth[0]
    a = upload(["The warranty period for the laptop is two years from purchase."], "laptop.pdf")["id"]
    b = upload(["The warranty period for the phone is one year from purchase."], "phone.pdf")["id"]
    r = client.post("/api/ask-multi", headers=h, json={"document_ids": [a, b], "question": "warranty period", "language": "English"}).json()
    assert r["grounded"] and {s["filename"] for s in r["sources"]} == {"laptop.pdf", "phone.pdf"}
    none = client.post("/api/ask-multi", headers=h, json={"document_ids": [a, b], "question": "zebra migration", "language": "English"}).json()
    assert not none["grounded"]


def test_report_export(client, auth, upload):
    h = auth[0]
    d = upload(BIO_PAGES)["id"]
    assert client.get(f"/api/documents/{d}/export/report", headers=h).status_code == 404
    for path in ("summary", "glossary", "actions"):
        assert client.post(f"/api/documents/{d}/{path}", headers=h, json=LANG).status_code == 200
    md = client.get(f"/api/documents/{d}/export/report", headers=h).text
    for expected in ("Test summary.", "Adenosine triphosphate", "Submit report", "Action plan"):
        assert expected in md


# ------------------------------------------------------------------ pure helpers

def test_numeric_extraction():
    nums = textproc.extract_numbers("Pay $1,200.50 by 12/03/2026 or 30 November 2026; 15% off, 7 items.")
    assert "$1,200.50" in nums and "12/03/2026" in nums and "30 november 2026" in nums and "15%" in nums and "7" in nums


def test_context_builder_truncates_and_keeps_markers():
    from app import services
    pages = [(i, ("page%d " % i) * 400) for i in range(1, 11)]
    text, truncated = services.build_context(pages, 3000)
    assert truncated and len(text) < 3600 and "[Page 1]" in text and "[Page 10]" in text
    text, truncated = services.build_context(pages, 3000, mode="headtail")
    assert truncated and "[Page 1]" in text and "[Page 10]" in text
    small, trunc = services.build_context([(1, "short")], 3000)
    assert not trunc and small == "[Page 1]\nshort"


# ------------------------------------------------------------------ OCR (SRS section 8: scanned PDF)

def _scanned_pdf() -> bytes:
    import pymupdf
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((60, 120), "Invoice number 4821 payable by March", fontsize=28)
    page.insert_text((60, 180), "Scanned document about solar energy", fontsize=28)
    pix = page.get_pixmap(dpi=150)
    out = pymupdf.open()
    new = out.new_page()
    new.insert_image(new.rect, pixmap=pix)          # image only: no extractable text layer
    data = out.tobytes()
    src.close(); out.close()
    return data


def test_scanned_pdf_without_ocr_is_reported(client, auth):
    r = client.post("/api/documents", headers=auth[0], files={"file": ("scan.pdf", _scanned_pdf(), "application/pdf")})
    assert r.status_code == 400 and "usable text" in r.json()["detail"] and "OCR" in r.json()["detail"]


def test_scanned_pdf_with_ocr(client, auth, monkeypatch):
    import shutil
    import pytest
    pytest.importorskip("pytesseract")
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract program not installed")
    from app import config
    monkeypatch.setattr(config, "ENABLE_OCR", True)
    r = client.post("/api/documents", headers=auth[0], files={"file": ("scan.pdf", _scanned_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    doc = r.json()
    assert doc["used_ocr"] is True
    text = client.get(f"/api/documents/{doc['id']}/pages/1", headers=auth[0]).json()["text"].lower()
    assert "solar" in text and "invoice" in text
