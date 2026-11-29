import json
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .. import ai, config, retrieval, services
from ..db import db
from ..deps import current_user, doc_dict, owned_doc
from ..pdf_utils import chunk_text, extract_pages, validate_pdf_bytes

router = APIRouter(prefix="/api", tags=["documents"])


class SummaryRequest(BaseModel):
    language: str = "English"
    refresh: bool = False


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    language: str = "English"


def check_language(language: str) -> str:
    if language not in config.LANGUAGES:
        raise HTTPException(400, f"Unsupported language '{language}'.")
    return language


@router.get("/dashboard")
def dashboard(user: dict = Depends(current_user)):
    with db() as conn:
        uid = user["id"]
        count = lambda sql: conn.execute(sql, (uid,)).fetchone()[0]  # noqa: E731
        recent_docs = conn.execute(
            "SELECT * FROM documents WHERE user_id = ? ORDER BY id DESC LIMIT 5", (uid,)).fetchall()
        recent_q = conn.execute(
            "SELECT m.content, m.created_at, d.id AS document_id, d.filename FROM messages m "
            "JOIN conversations c ON c.id = m.conversation_id JOIN documents d ON d.id = c.document_id "
            "WHERE d.user_id = ? AND m.role = 'user' ORDER BY m.id DESC LIMIT 5", (uid,)).fetchall()
        return {
            "stats": {
                "documents": count("SELECT COUNT(*) FROM documents WHERE user_id = ?"),
                "pages": count("SELECT COALESCE(SUM(page_count), 0) FROM documents WHERE user_id = ?"),
                "saved_terms": count("SELECT COUNT(*) FROM vocabulary WHERE user_id = ?"),
                "bookmarks": count("SELECT COUNT(*) FROM bookmarks WHERE user_id = ?"),
                "comparisons": count("SELECT COUNT(*) FROM comparisons WHERE user_id = ?"),
            },
            "recent_documents": [doc_dict(r) for r in recent_docs],
            "recent_questions": [dict(r) for r in recent_q],
        }


@router.post("/documents")
def upload_document(file: UploadFile = File(...), user: dict = Depends(current_user)):
    data = file.file.read()
    filename = (file.filename or "upload.pdf")[:200]
    validate_pdf_bytes(data, filename)                         # FR-02
    pages, used_ocr, headings = extract_pages(data)            # FR-03 / FR-04 (raises PDFError)

    stored_name = f"{uuid.uuid4().hex}.pdf"                    # never the user's file name
    (config.UPLOAD_DIR / stored_name).write_bytes(data)
    try:
        with db() as conn:
            doc_id = conn.execute(
                "INSERT INTO documents (user_id, filename, stored_name, page_count, used_ocr) VALUES (?, ?, ?, ?, ?)",
                (user["id"], filename, stored_name, len(pages), int(used_ocr))).lastrowid
            conn.executemany("INSERT INTO document_pages (document_id, page_number, text) VALUES (?, ?, ?)",
                             [(doc_id, i + 1, t) for i, t in enumerate(pages)])
            conn.executemany("INSERT INTO sections (document_id, title, page_number, level) VALUES (?, ?, ?, ?)",
                             [(doc_id, h["title"], h["page_number"], h["level"]) for h in headings])
            retrieval.index_document(conn, doc_id, [(i + 1, c) for i, t in enumerate(pages) for c in chunk_text(t)])
            row = owned_doc(conn, doc_id, user)
    except Exception:
        (config.UPLOAD_DIR / stored_name).unlink(missing_ok=True)
        raise
    return doc_dict(row)


@router.get("/documents")
def list_documents(user: dict = Depends(current_user)):
    with db() as conn:
        rows = conn.execute("SELECT * FROM documents WHERE user_id = ? ORDER BY id DESC", (user["id"],)).fetchall()
    return {"documents": [doc_dict(r) for r in rows]}


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        return doc_dict(owned_doc(conn, doc_id, user))


@router.get("/documents/{doc_id}/pages/{page}")
def get_page(doc_id: int, page: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_doc(conn, doc_id, user)
        row = conn.execute("SELECT text FROM document_pages WHERE document_id = ? AND page_number = ?",
                           (doc_id, page)).fetchone()
    if not row:
        raise HTTPException(404, "Page not found.")
    return {"page": page, "text": row["text"]}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(current_user)):
    """Removes the stored PDF and every derived record (pages, summaries, glossary, vocabulary links, ...)."""
    with db() as conn:
        row = owned_doc(conn, doc_id, user)
        retrieval.delete_index(conn, doc_id)
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))   # cascades
    (config.UPLOAD_DIR / row["stored_name"]).unlink(missing_ok=True)
    return {"deleted": doc_id}


@router.post("/documents/{doc_id}/summary")
def summarize(doc_id: int, req: SummaryRequest, user: dict = Depends(current_user)):
    language = check_language(req.language)
    with db() as conn:
        owned_doc(conn, doc_id, user)
        if not req.refresh:
            cached = conn.execute("SELECT content FROM summaries WHERE document_id = ? AND language = ?",
                                  (doc_id, language)).fetchone()
            if cached:
                return {**json.loads(cached["content"]), "cached": True}
        pages = services.get_pages(conn, doc_id)

    batches = services.build_batches(pages)
    note = None
    if len(batches) > config.MAX_SUMMARY_BATCHES:
        # NFR-02: very long document. Keep every page represented (so the summary covers the whole document)
        # by condensing each page to its opening text, instead of dropping the later pages.
        budget = config.MAX_SUMMARY_BATCHES * config.SUMMARY_BATCH_CHARS
        per_page = max(200, budget // max(1, len(pages)))
        condensed = [(n, t[:per_page]) for n, t in pages]
        total = sum(len(t) for _, t in condensed)
        batches = services.build_batches(condensed, size=-(-total // config.MAX_SUMMARY_BATCHES) + per_page)
        note = "This document is very long, so each page was condensed to its opening text before summarising."

    sections = []
    if len(batches) == 1:
        material = batches[0][1]
    else:
        for page_range, text in batches:                       # FR-07 section-wise (page-range) summaries
            sections.append({"pages": page_range, "summary": ai.summarize_batch(text, page_range, language)})
        material = "\n\n".join(f"Pages {s['pages']}: {s['summary']}" for s in sections)

    result = ai.summarize_document(material, language)
    result["sections"] = sections
    result["note"] = note
    with db() as conn:
        conn.execute(
            "INSERT INTO summaries (document_id, language, content) VALUES (?, ?, ?) "
            "ON CONFLICT(document_id, language) DO UPDATE SET content = excluded.content, created_at = CURRENT_TIMESTAMP",
            (doc_id, language, json.dumps(result)))
    return {**result, "cached": False}


NO_EVIDENCE = "The document does not provide enough information to answer this question."


def sources_from(passages: list[dict], with_doc: dict | None = None) -> list[dict]:
    seen, sources = set(), []
    for p in passages:
        key = (p.get("document_id"), p["page"])
        if key in seen:
            continue
        seen.add(key)
        s = {"page": p["page"], "snippet": p["text"][:240]}
        if with_doc is not None:
            s["document_id"] = p["document_id"]
            s["filename"] = with_doc[p["document_id"]]
        sources.append(s)
    return sorted(sources, key=lambda s: (s.get("document_id") or 0, s["page"]))


@router.post("/documents/{doc_id}/ask")
def ask(doc_id: int, req: AskRequest, user: dict = Depends(current_user)):
    language = check_language(req.language)
    with db() as conn:
        owned_doc(conn, doc_id, user)
        passages = retrieval.search(conn, doc_id, req.question)
        conv = conn.execute("SELECT id FROM conversations WHERE document_id = ? ORDER BY id DESC LIMIT 1",
                            (doc_id,)).fetchone()
        conv_id = conv["id"] if conv else conn.execute(
            "INSERT INTO conversations (document_id) VALUES (?)", (doc_id,)).lastrowid
        conn.execute("INSERT INTO messages (conversation_id, role, content, language) VALUES (?, 'user', ?, ?)",
                     (conv_id, req.question, language))

    if not passages:                       # UC-03 alternative flow: no AI call, nothing fabricated
        answer, sources = NO_EVIDENCE, []
    else:
        answer = ai.answer_question(req.question, passages, language)
        sources = sources_from(passages)

    with db() as conn:
        conn.execute(
            "INSERT INTO messages (conversation_id, role, content, language, sources) VALUES (?, 'assistant', ?, ?, ?)",
            (conv_id, answer, language, json.dumps(sources)))
    return {"answer": answer, "sources": sources, "grounded": bool(passages)}


@router.get("/documents/{doc_id}/messages")
def messages(doc_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        owned_doc(conn, doc_id, user)
        rows = conn.execute(
            "SELECT m.role, m.content, m.language, m.sources FROM messages m "
            "JOIN conversations c ON c.id = m.conversation_id WHERE c.document_id = ? ORDER BY m.id",
            (doc_id,)).fetchall()
    return {"messages": [
        {"role": r["role"], "content": r["content"], "language": r["language"],
         "sources": json.loads(r["sources"]) if r["sources"] else []} for r in rows]}


@router.get("/documents/{doc_id}/export/summary", response_class=PlainTextResponse)
def export_summary(doc_id: int, language: str = Query("English"), user: dict = Depends(current_user)):
    """FR-13: downloadable summary (Markdown). The full multi-module report is in tools.py."""
    language = check_language(language)
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        row = conn.execute("SELECT content FROM summaries WHERE document_id = ? AND language = ?",
                           (doc_id, language)).fetchone()
    if not row:
        raise HTTPException(404, "No summary generated yet for this language. Generate it first.")
    s = json.loads(row["content"])
    lines = [f"# {doc['filename']}", f"*Category: {s.get('category', 'Other')} · Language: {language}*", "",
             "## Summary", s["summary"], ""]
    if s.get("key_points"):
        lines += ["## Key points"] + [f"- {p}" for p in s["key_points"]] + [""]
    if s.get("sections"):
        lines += ["## Section-wise summaries"] + [f"- **Pages {x['pages']}:** {x['summary']}" for x in s["sections"]] + [""]
    lines.append("_Generated by DocuLens AI. AI-generated content may contain errors; verify against the source._")
    return PlainTextResponse("\n".join(lines), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="summary-{doc_id}.md"'})
