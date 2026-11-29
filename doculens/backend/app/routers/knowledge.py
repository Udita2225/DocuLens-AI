"""Module 3 (Smart Context Dictionary and Vocabulary)."""
import json
import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import ai, config, services
from ..db import db
from ..deps import current_user, owned_doc
from .documents import check_language

router = APIRouter(prefix="/api", tags=["knowledge"])


class GenerateRequest(BaseModel):
    language: str = "English"
    refresh: bool = False


class ExplainRequest(BaseModel):
    term: str = Field(min_length=1, max_length=120)
    language: str = "English"


class VocabSave(BaseModel):
    term: str = Field(min_length=1, max_length=120)
    meaning: str = Field(min_length=1, max_length=1500)
    document_id: int | None = None
    data: dict = {}


class QuizRequest(BaseModel):
    count: int = Field(default=5, ge=1, le=15)
    language: str = "English"


# ------------------------------------------------------------------ glossary & explanations

def _glossary_rows(conn, doc_id: int, language: str) -> list[dict]:
    return [{"term": r["term"], "kind": r["kind"], "meaning": r["meaning"], "expansion": r["expansion"],
             "pages": json.loads(r["pages"])} for r in conn.execute(
        "SELECT * FROM glossary WHERE document_id = ? AND language = ? ORDER BY term COLLATE NOCASE",
        (doc_id, language))]


@router.post("/documents/{doc_id}/glossary")
def glossary(doc_id: int, req: GenerateRequest, user: dict = Depends(current_user)):
    """FR-21/22/25/26/30: document-specific glossary with abbreviation expansions and page references."""
    language = check_language(req.language)
    with db() as conn:
        owned_doc(conn, doc_id, user)
        rows = _glossary_rows(conn, doc_id, language)
        if rows and not req.refresh:
            return {"terms": rows, "cached": True}
        pages = services.get_pages(conn, doc_id)

    context, truncated = services.build_context(pages, config.CONTEXT_CHARS)
    data = ai.glossary_extract(context, language)
    raw = data.get("terms", []) if isinstance(data.get("terms"), list) else []
    terms, seen = [], set()
    for t in raw:
        if not isinstance(t, dict):
            continue
        term = services.clean_str(t.get("term"), 80)
        if not term or term.lower() in seen:
            continue
        seen.add(term.lower())
        terms.append({
            "term": term, "kind": services.clean_str(t.get("kind"), 20) or "technical",
            "meaning": services.clean_str(t.get("meaning"), 500),
            "expansion": services.clean_str(t.get("expansion"), 200) or None,
            "pages": [m["page"] for m in services.find_term(pages, term, limit=6)],
        })
    if not terms:
        raise ai.AIError("No glossary terms could be extracted from this document.")
    with db() as conn:
        conn.execute("DELETE FROM glossary WHERE document_id = ? AND language = ?", (doc_id, language))
        conn.executemany(
            "INSERT INTO glossary (document_id, language, term, kind, meaning, expansion, pages) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(doc_id, language, t["term"], t["kind"], t["meaning"], t["expansion"], json.dumps(t["pages"])) for t in terms])
        rows = _glossary_rows(conn, doc_id, language)
    return {"terms": rows, "cached": False, "note": "Only part of this long document was analysed." if truncated else None}


@router.post("/documents/{doc_id}/explain")
def explain(doc_id: int, req: ExplainRequest, user: dict = Depends(current_user)):
    """FR-23/24/25/26/27: explain a selected word or term using its context in the document."""
    language = check_language(req.language)
    term = req.term.strip()
    with db() as conn:
        owned_doc(conn, doc_id, user)
        pages = services.get_pages(conn, doc_id)
    passages = services.find_term(pages, term, limit=4)
    data = ai.explain_term(term, passages, language)
    return {
        "term": term,
        "in_document": bool(passages),
        "meaning": services.clean_str(data.get("meaning"), 800),
        "contextual_meaning": services.clean_str(data.get("contextual_meaning"), 800) or None if passages else None,
        "expansion": services.clean_str(data.get("expansion"), 200) or None,
        "translation": services.clean_str(data.get("translation"), 800) or None,
        "synonyms": services.clean_list(data.get("synonyms"), 8, 60),
        "antonyms": services.clean_list(data.get("antonyms"), 8, 60),
        "related_terms": services.clean_list(data.get("related_terms"), 8, 60),
        "examples": services.clean_list(data.get("examples"), 3, 300),
        "pages": [p["page"] for p in passages],
        "context": passages,
    }


# ------------------------------------------------------------------ personal vocabulary

@router.get("/vocab")
def list_vocab(user: dict = Depends(current_user)):
    with db() as conn:
        rows = conn.execute(
            "SELECT v.*, d.filename FROM vocabulary v LEFT JOIN documents d ON d.id = v.document_id "
            "WHERE v.user_id = ? ORDER BY v.id DESC", (user["id"],)).fetchall()
    return {"terms": [{"id": r["id"], "term": r["term"], "meaning": r["meaning"], "document_id": r["document_id"],
                       "filename": r["filename"], "data": json.loads(r["data"]), "created_at": r["created_at"]}
                      for r in rows]}


@router.post("/vocab")
def save_vocab(v: VocabSave, user: dict = Depends(current_user)):
    """FR-28: save a term to the personal vocabulary collection (updating it if already saved)."""
    with db() as conn:
        if v.document_id is not None:
            owned_doc(conn, v.document_id, user)
        conn.execute(
            "INSERT INTO vocabulary (user_id, document_id, term, meaning, data) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id, term) DO UPDATE SET meaning = excluded.meaning, data = excluded.data, "
            "document_id = excluded.document_id",
            (user["id"], v.document_id, v.term.strip(), v.meaning.strip(), json.dumps(v.data)[:8000]))
        row = conn.execute("SELECT id FROM vocabulary WHERE user_id = ? AND term = ?", (user["id"], v.term.strip())).fetchone()
    return {"id": row["id"], "term": v.term.strip()}


@router.delete("/vocab/{vocab_id}")
def delete_vocab(vocab_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        cur = conn.execute("DELETE FROM vocabulary WHERE id = ? AND user_id = ?", (vocab_id, user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Saved term not found.")
    return {"deleted": vocab_id}


@router.post("/vocab/quiz")
def vocab_quiz(req: QuizRequest, user: dict = Depends(current_user)):
    """FR-29: practice questions generated from the user's saved terms."""
    language = check_language(req.language)
    with db() as conn:
        rows = conn.execute("SELECT term, meaning FROM vocabulary WHERE user_id = ?", (user["id"],)).fetchall()
    if not rows:
        raise HTTPException(400, "Save some terms to your vocabulary first, then start a quiz.")
    sample = [dict(r) for r in rows]
    random.shuffle(sample)
    sample = sample[:20]
    data = ai.quiz_generate(sample, min(req.count, max(1, len(sample) * 2)), language)
    questions = []
    for q in data.get("questions", []) if isinstance(data.get("questions"), list) else []:
        if not isinstance(q, dict):
            continue
        options = services.clean_list(q.get("options"), 4, 200)
        idx = services.to_int(q.get("answer_index"))
        question = services.clean_str(q.get("question"), 400)
        if question and len(options) == 4 and idx is not None and 0 <= idx < 4:
            questions.append({"question": question, "options": options, "answer_index": idx,
                              "explanation": services.clean_str(q.get("explanation"), 400)})
    if not questions:
        raise ai.AIError("The AI could not produce valid quiz questions. Please retry.")
    return {"questions": questions[: req.count]}
