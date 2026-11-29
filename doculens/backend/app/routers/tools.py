"""Module 7: ActionLens and document utilities (tables to Excel, translation, full report export)."""
import io
import json

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from openpyxl import Workbook
from pydantic import BaseModel, Field

from .. import ai, config, services
from ..db import db
from ..deps import current_user, owned_doc
from .documents import check_language

router = APIRouter(prefix="/api", tags=["tools"])


class ActionRequest(BaseModel):
    language: str = "English"
    refresh: bool = False


class TranslateRequest(BaseModel):
    language: str = "English"
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)


# ------------------------------------------------------------------ ActionLens

@router.post("/documents/{doc_id}/actions")
def actions(doc_id: int, req: ActionRequest, user: dict = Depends(current_user)):
    """FR-58..FR-62: deadlines, requirements, checklist, unclear/missing information and an action plan."""
    language = check_language(req.language)
    with db() as conn:
        owned_doc(conn, doc_id, user)
        cached = None if req.refresh else services.get_analysis(conn, doc_id, "actions", language)
        if cached:
            return {**cached, "cached": True}
        pages = services.get_pages(conn, doc_id)

    batches = services.build_batches(pages)
    note = None
    if len(batches) > config.MAX_ACTION_BATCHES:
        batches = batches[: config.MAX_ACTION_BATCHES]
        note = f"This document is long; only pages up to {batches[-1][0].split('-')[-1]} were analysed."

    deadlines, requirements, checklist = [], [], []
    seen: set[tuple[str, str]] = set()

    def add(bucket, kind, key, item):
        k = (kind, key.lower())
        if key and k not in seen:
            seen.add(k)
            bucket.append(item)

    for _, text in batches:
        data = ai.actions_extract_batch(text, language)
        for d in data.get("deadlines", []) if isinstance(data.get("deadlines"), list) else []:
            if isinstance(d, dict):
                desc = services.clean_str(d.get("description"), 400)
                add(deadlines, "d", f"{d.get('date')}|{desc}", {
                    "date": services.clean_str(d.get("date"), 60), "description": desc,
                    "page": services.to_int(d.get("page"))})
        for r in data.get("requirements", []) if isinstance(data.get("requirements"), list) else []:
            if isinstance(r, dict):
                t = services.clean_str(r.get("text"), 500)
                add(requirements, "r", t, {"text": t, "page": services.to_int(r.get("page"))})
        for c in data.get("checklist", []) if isinstance(data.get("checklist"), list) else []:
            if isinstance(c, dict):
                t = services.clean_str(c.get("task"), 400)
                add(checklist, "c", t, {"task": t, "page": services.to_int(c.get("page"))})

    if deadlines or requirements or checklist:
        plan_raw = ai.actions_plan(json.dumps({"deadlines": deadlines, "requirements": requirements,
                                               "checklist": checklist})[:12000], language)
    else:
        plan_raw = {}
    plan = []
    for i, p in enumerate(plan_raw.get("action_plan", []) if isinstance(plan_raw.get("action_plan"), list) else [], 1):
        if isinstance(p, dict) and p.get("task"):
            plan.append({"step": services.to_int(p.get("step"), i), "task": services.clean_str(p.get("task"), 400),
                         "due": services.clean_str(p.get("due"), 60) or None,
                         "priority": services.clean_str(p.get("priority"), 10).lower() or "medium"})
    result = {
        "deadlines": deadlines, "requirements": requirements, "checklist": checklist,
        "unclear_or_missing": services.clean_list(plan_raw.get("unclear_or_missing"), 15),
        "action_plan": plan, "note": note,
        "empty": not (deadlines or requirements or checklist),
    }
    with db() as conn:
        services.save_analysis(conn, doc_id, "actions", language, result)
        conn.execute("DELETE FROM action_items WHERE document_id = ?", (doc_id,))
        rows = ([(doc_id, "deadline", d["description"], d["date"], d["page"]) for d in deadlines]
                + [(doc_id, "requirement", r["text"], None, r["page"]) for r in requirements]
                + [(doc_id, "checklist", c["task"], None, c["page"]) for c in checklist])
        conn.executemany("INSERT INTO action_items (document_id, kind, description, due_date, page_number) VALUES (?, ?, ?, ?, ?)", rows)
    return {**result, "cached": False}


# ------------------------------------------------------------------ tables -> Excel (FR-63)

@router.get("/documents/{doc_id}/tables/export")
def export_tables(doc_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
    path = config.UPLOAD_DIR / doc["stored_name"]
    wb, count = Workbook(), 0
    wb.remove(wb.active)
    try:
        pdf = pymupdf.open(str(path))
        try:
            for pno, page in enumerate(pdf, 1):
                for ti, table in enumerate(page.find_tables().tables, 1):
                    rows = table.extract()
                    if not rows or len(rows) < 2:
                        continue
                    ws = wb.create_sheet(f"p{pno}_t{ti}"[:31])
                    for r in rows:
                        ws.append([("" if c is None else str(c).strip()) for c in r])
                    count += 1
        finally:
            pdf.close()
    except Exception:
        raise HTTPException(500, "Table extraction failed for this document. Please try again.")
    if count == 0:
        raise HTTPException(404, "No tables were reliably detected in this document.")
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="tables-{doc_id}.xlsx"'})


# ------------------------------------------------------------------ translation (FR-64)

@router.post("/documents/{doc_id}/translate")
def translate(doc_id: int, req: TranslateRequest, user: dict = Depends(current_user)):
    language = check_language(req.language)
    if req.end_page < req.start_page:
        raise HTTPException(400, "End page must not be before the start page.")
    if req.end_page - req.start_page + 1 > config.MAX_TRANSLATE_PAGES:
        raise HTTPException(400, f"Translate at most {config.MAX_TRANSLATE_PAGES} pages at a time.")
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        if req.end_page > doc["page_count"]:
            raise HTTPException(400, "Page range is outside the document.")
        pages = [(n, t) for n, t in services.get_pages(conn, doc_id) if req.start_page <= n <= req.end_page]
    out = []
    for n, text in pages:
        out.append({"page": n, "translation": ai.translate_text(text[:6000], language) if text.strip() else ""})
    return {"language": language, "pages": out}


# ------------------------------------------------------------------ full report export (FR-13)

@router.get("/documents/{doc_id}/export/report", response_class=PlainTextResponse)
def export_report(doc_id: int, language: str = Query("English"), user: dict = Depends(current_user)):
    """Markdown analysis report combining every analysis already generated for this document and language."""
    language = check_language(language)
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        summary = conn.execute("SELECT content FROM summaries WHERE document_id = ? AND language = ?",
                               (doc_id, language)).fetchone()
        gloss = conn.execute("SELECT term, meaning, expansion FROM glossary WHERE document_id = ? AND language = ? ORDER BY term",
                             (doc_id, language)).fetchall()
        research = services.get_analysis(conn, doc_id, "research", language)
        act = services.get_analysis(conn, doc_id, "actions", language)
    if not (summary or gloss or research or act):
        raise HTTPException(404, "Nothing to export yet. Generate a summary or another analysis first.")

    L = [f"# Analysis report: {doc['filename']}", f"*Language: {language} · {doc['page_count']} pages*", ""]
    if summary:
        s = json.loads(summary["content"])
        L += ["## Summary", f"*Category: {s.get('category', 'Other')}*", "", s["summary"], ""]
        if s.get("key_points"):
            L += ["### Key points"] + [f"- {p}" for p in s["key_points"]] + [""]
        if s.get("sections"):
            L += ["### Section-wise summaries"] + [f"- **Pages {x['pages']}:** {x['summary']}" for x in s["sections"]] + [""]
    if gloss:
        L += ["## Glossary"] + [f"- **{g['term']}**{' (' + g['expansion'] + ')' if g['expansion'] else ''}: {g['meaning']}" for g in gloss] + [""]
    if research:
        L += ["## Research analysis", f"**Problem:** {research['research_problem']}", "",
              f"**Methodology:** {research['methodology']}", "", f"**Results:** {research['results']}", ""]
        for title, key in (("Limitations", "limitations"), ("Future scope", "future_scope"),
                           ("Research gaps stated by the authors", "research_gaps_stated"),
                           ("AI-suggested research questions (not from the paper)", "suggested_questions")):
            if research.get(key):
                L += [f"### {title}"] + [f"- {x}" for x in research[key]] + [""]
    if act:
        L.append("## ActionLens")
        if act["deadlines"]:
            L += ["### Deadlines"] + [f"- {d['date']}: {d['description']}" + (f" (p. {d['page']})" if d['page'] else "") for d in act["deadlines"]]
        if act["requirements"]:
            L += ["### Requirements"] + [f"- {r['text']}" + (f" (p. {r['page']})" if r['page'] else "") for r in act["requirements"]]
        if act["checklist"]:
            L += ["### Checklist"] + [f"- [ ] {c['task']}" for c in act["checklist"]]
        if act["unclear_or_missing"]:
            L += ["### Unclear or possibly missing information"] + [f"- {u}" for u in act["unclear_or_missing"]]
        if act["action_plan"]:
            L += ["### Action plan"] + [f"{p['step']}. {p['task']}" + (f" — due {p['due']}" if p['due'] else "") for p in act["action_plan"]]
        L.append("")
    L.append("_Generated by DocuLens AI. AI-generated content may contain errors; verify against the source document._")
    return PlainTextResponse("\n".join(L), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="report-{doc_id}.md"'})
