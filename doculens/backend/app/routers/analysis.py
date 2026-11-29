"""Module 5 (Document Comparison), Module 6 (Research Paper Intelligence) and multi-document Q&A."""
import json
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import ai, config, retrieval, services, textproc
from ..db import db
from ..deps import current_user, owned_doc
from .documents import NO_EVIDENCE, check_language, sources_from

router = APIRouter(prefix="/api", tags=["analysis"])


class CompareRequest(BaseModel):
    document_ids: list[int] = Field(min_length=2, max_length=config.MAX_COMPARE_DOCS)
    language: str = "English"


class ResearchRequest(BaseModel):
    language: str = "English"
    refresh: bool = False


class MultiAskRequest(BaseModel):
    document_ids: list[int] = Field(min_length=1, max_length=config.MAX_COMPARE_DOCS)
    question: str = Field(min_length=2, max_length=1000)
    language: str = "English"


def _unique(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


# ------------------------------------------------------------------ comparison

@router.post("/compare")
def compare(req: CompareRequest, user: dict = Depends(current_user)):
    """FR-39..FR-46. Differences are computed locally (sentence diff, numbers, requirement cues); the AI only
    adds a short narrative on conclusions. If the AI is unavailable the local results are still returned."""
    language = check_language(req.language)
    ids = _unique(req.document_ids)
    if len(ids) < 2:
        raise HTTPException(400, "Select at least two different documents to compare.")
    with db() as conn:
        docs = {i: owned_doc(conn, i, user) for i in ids}
        data = {i: (services.get_pages(conn, i), services.get_headings(conn, i)) for i in ids}

    base_id = ids[0]
    base_pages, base_heads = data[base_id]
    base_sents = textproc.split_sentences(base_pages)[: config.MAX_COMPARE_SENTENCES]
    comparisons, failures = [], []
    for other in ids[1:]:
        try:
            pages, heads = data[other]
            sents = textproc.split_sentences(pages)[: config.MAX_COMPARE_SENTENCES]
            if not base_sents or not sents:
                raise ValueError("no usable text")
            diff = textproc.compare_sentences(base_sents, sents)
            diff.update(textproc.compare_headings(base_heads, heads))
            diff["document"] = {"id": other, "filename": docs[other]["filename"]}
            comparisons.append(diff)
        except Exception:
            failures.append({"id": other, "filename": docs[other]["filename"],
                             "reason": "This document could not be compared (no comparable text)."})

    ai_insights, ai_error = None, None
    if comparisons:
        parts = []
        for i in ids:
            pages = data[i][0]
            ctx, _ = services.build_context(pages, 3500, mode="headtail")
            parts.append(f"=== DOCUMENT {i}: {docs[i]['filename']} ===\n{ctx}")
        stats = "\n".join(f"{c['document']['filename']} vs base: {c['counts']}, similarity {c['similarity']}"
                          for c in comparisons)
        try:
            raw = ai.compare_insights("\n\n".join(parts) + f"\n\n=== DIFF STATISTICS ===\n{stats}", language)
            ai_insights = {
                "overall": services.clean_str(raw.get("overall"), 1200),
                "key_differences": services.clean_list(raw.get("key_differences"), 12, 400),
                "conclusion_comparison": services.clean_str(raw.get("conclusion_comparison"), 1200),
            }
        except ai.AIError as e:
            ai_error = str(e)

    result = {"base": {"id": base_id, "filename": docs[base_id]["filename"]}, "comparisons": comparisons,
              "failures": failures, "ai": ai_insights, "ai_error": ai_error}
    if not comparisons:
        raise HTTPException(422, "None of the selected documents could be compared: "
                            + ", ".join(f["filename"] for f in failures))
    with db() as conn:
        cid = conn.execute("INSERT INTO comparisons (user_id, document_ids, result) VALUES (?, ?, ?)",
                           (user["id"], json.dumps(ids), json.dumps(result))).lastrowid
    return {**result, "id": cid}


@router.get("/comparisons")
def list_comparisons(user: dict = Depends(current_user)):
    with db() as conn:
        rows = conn.execute("SELECT id, document_ids, created_at FROM comparisons WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                            (user["id"],)).fetchall()
    return {"comparisons": [{"id": r["id"], "document_ids": json.loads(r["document_ids"]), "created_at": r["created_at"]}
                            for r in rows]}


@router.get("/comparisons/{comparison_id}")
def get_comparison(comparison_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        row = conn.execute("SELECT id, result FROM comparisons WHERE id = ? AND user_id = ?",
                           (comparison_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Comparison not found.")
    return {**json.loads(row["result"]), "id": row["id"]}


# ------------------------------------------------------------------ research paper intelligence

_CANONICAL = [
    ("Abstract", r"abstract"), ("Introduction", r"introduction|background"),
    ("Literature review", r"literature review|related work"),
    ("Methodology", r"method|approach|experiment|materials"), ("Results", r"result|evaluation|findings"),
    ("Discussion", r"discussion"), ("Conclusion", r"conclusion|future work"),
    ("References", r"references|bibliography"),
]


def research_structure(headings: list[dict]) -> list[dict]:
    """FR-47: map detected headings onto the usual research-paper sections."""
    out = []
    for name, pattern in _CANONICAL:
        for h in headings:
            if re.search(pattern, h["title"], re.IGNORECASE):
                out.append({"section": name, "heading": h["title"], "page": h["page_number"]})
                break
    return out


def get_research(doc, language: str, refresh: bool = False) -> dict:
    """Return (and cache) the research analysis of a document the caller already verified they own."""
    doc_id = doc["id"]
    with db() as conn:
        cached = None if refresh else services.get_analysis(conn, doc_id, "research", language)
        if cached:
            return {**cached, "cached": True}
        pages = services.get_pages(conn, doc_id)
        headings = services.get_headings(conn, doc_id)
    body_pages, _ = textproc.split_references(pages)
    refs = textproc.extract_references(pages)
    context, truncated = services.build_context(body_pages, config.CONTEXT_CHARS, mode="headtail")
    raw = ai.research_extract(context, language)

    s, l = services.clean_str, services.clean_list
    result = {
        "looks_like_research_paper": bool(raw.get("looks_like_research_paper", True)),
        "title": s(raw.get("title"), 300) or doc["filename"],
        "structure": research_structure(headings),
        "research_problem": s(raw.get("research_problem"), 1200),
        "abstract": s(raw.get("abstract"), 2000),
        "objectives": l(raw.get("objectives"), 10),
        "literature_review": s(raw.get("literature_review"), 1500),
        "methodology": s(raw.get("methodology"), 1500),
        "methodology_simple": s(raw.get("methodology_simple"), 1500),
        "datasets": l(raw.get("datasets"), 10),
        "results": s(raw.get("results"), 1500),
        "limitations": l(raw.get("limitations"), 10),
        "future_scope": l(raw.get("future_scope"), 10),
        "research_gaps_stated": l(raw.get("research_gaps_stated"), 10),      # FR-53 (explicit only)
        "suggested_questions": l(raw.get("suggested_questions"), 8),         # FR-54 (AI suggestions)
        "understanding_questions": [
            {"question": s(q.get("question"), 400), "answer": s(q.get("answer"), 600)}
            for q in (raw.get("understanding_questions") or []) if isinstance(q, dict) and q.get("question")][:8],
        "references": refs,                                                  # FR-51
        "note": "Only part of this long paper was analysed." if truncated else None,
    }
    with db() as conn:
        services.save_analysis(conn, doc_id, "research", language, result)
    return {**result, "cached": False}


@router.post("/documents/{doc_id}/research")
def research(doc_id: int, req: ResearchRequest, user: dict = Depends(current_user)):
    language = check_language(req.language)
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
    return get_research(doc, language, req.refresh)


@router.post("/research/compare")
def research_compare(req: CompareRequest, user: dict = Depends(current_user)):
    """FR-55/FR-57: compare methodologies, datasets and findings; find references shared by the papers."""
    language = check_language(req.language)
    ids = _unique(req.document_ids)
    if len(ids) < 2:
        raise HTTPException(400, "Select at least two different papers to compare.")
    with db() as conn:
        docs = [owned_doc(conn, i, user) for i in ids]
    analyses = [(d, get_research(d, language)) for d in docs]

    material = "\n\n".join(
        f"=== PAPER: {d['filename']} ===\nProblem: {a['research_problem']}\nMethodology: {a['methodology']}\n"
        f"Datasets: {'; '.join(a['datasets'])}\nResults: {a['results']}\nLimitations: {'; '.join(a['limitations'])}"
        for d, a in analyses)
    raw = ai.research_compare(material, language)

    def rows(key):
        return [{"paper": s_(r.get("paper"), 200), "summary": s_(r.get("summary"), 800)}
                for r in (raw.get(key) or []) if isinstance(r, dict)][:8]
    s_ = services.clean_str
    comparison = {
        "methodologies": rows("methodologies"), "datasets": rows("datasets"), "findings": rows("findings"),
        "similarities": services.clean_list(raw.get("similarities"), 10),
        "differences": services.clean_list(raw.get("differences"), 10),
        "overall": s_(raw.get("overall"), 1200),
    }
    matches = textproc.match_references(
        [{"id": d["id"], "filename": d["filename"], "references": a["references"]} for d, a in analyses])
    return {"papers": [{"id": d["id"], "filename": d["filename"], "title": a["title"],
                        "reference_count": len(a["references"])} for d, a in analyses],
            "comparison": comparison, "matching_references": matches}


# ------------------------------------------------------------------ multi-document Q&A (FR-65)

@router.post("/ask-multi")
def ask_multi(req: MultiAskRequest, user: dict = Depends(current_user)):
    language = check_language(req.language)
    ids = _unique(req.document_ids)
    with db() as conn:
        names = {i: owned_doc(conn, i, user)["filename"] for i in ids}
        passages = retrieval.search_multi(conn, ids, req.question, k=config.TOP_K_CHUNKS + 2)
    if not passages:
        return {"answer": NO_EVIDENCE, "sources": [], "grounded": False}
    for p in passages:
        p["filename"] = names[p["document_id"]]
    answer = ai.answer_question(req.question, passages, language, multi=True)
    return {"answer": answer, "sources": sources_from(passages, with_doc=names), "grounded": True}
