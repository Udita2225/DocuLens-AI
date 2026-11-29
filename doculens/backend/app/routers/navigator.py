"""Module 4: Smart Reading Navigator (reading time, sections, important pages, progress, bookmarks)."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import retrieval, services, textproc
from ..db import db
from ..deps import current_user, owned_doc

router = APIRouter(prefix="/api", tags=["navigator"])


class ProgressUpdate(BaseModel):
    page: int = Field(ge=1)


class GoalRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=300)


class BookmarkCreate(BaseModel):
    page: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=300)


def _progress(conn, user_id: int, doc) -> dict:
    row = conn.execute("SELECT last_page, pages_read FROM reading_progress WHERE user_id = ? AND document_id = ?",
                       (user_id, doc["id"])).fetchone()
    read = json.loads(row["pages_read"]) if row else []
    return {"last_page": row["last_page"] if row else 1, "pages_read": len(read), "read_pages": read,
            "percent": round(100 * len(read) / doc["page_count"]) if doc["page_count"] else 0}


@router.get("/documents/{doc_id}/navigator")
def navigator(doc_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        pages = services.get_pages(conn, doc_id)
        headings = services.get_headings(conn, doc_id)
        progress = _progress(conn, user["id"], doc)
        bookmarks = [dict(r) for r in conn.execute(
            "SELECT id, page_number, note FROM bookmarks WHERE user_id = ? AND document_id = ? ORDER BY page_number",
            (user["id"], doc_id))]
    return {
        "page_count": doc["page_count"],
        "reading_time": textproc.reading_time(pages),                       # FR-31
        "sections": headings,                                                # FR-32 / FR-35
        "important_pages": textproc.important_pages(pages, headings),        # FR-33
        "important_paragraphs": textproc.important_paragraphs(pages),
        "progress": progress,                                                # FR-34
        "bookmarks": bookmarks,
    }


@router.post("/documents/{doc_id}/progress")
def update_progress(doc_id: int, body: ProgressUpdate, user: dict = Depends(current_user)):
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        if body.page > doc["page_count"]:
            raise HTTPException(400, "Page is outside the document.")
        row = conn.execute("SELECT pages_read FROM reading_progress WHERE user_id = ? AND document_id = ?",
                           (user["id"], doc_id)).fetchone()
        read = set(json.loads(row["pages_read"])) if row else set()
        read.add(body.page)
        conn.execute(
            "INSERT INTO reading_progress (user_id, document_id, last_page, pages_read) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, document_id) DO UPDATE SET last_page = excluded.last_page, "
            "pages_read = excluded.pages_read, updated_at = CURRENT_TIMESTAMP",
            (user["id"], doc_id, body.page, json.dumps(sorted(read))))
        return _progress(conn, user["id"], doc)


@router.post("/documents/{doc_id}/recommend")
def recommend(doc_id: int, body: GoalRequest, user: dict = Depends(current_user)):
    """FR-36: recommend pages/sections relevant to the reader's goal (local full-text ranking)."""
    with db() as conn:
        owned_doc(conn, doc_id, user)
        hits = retrieval.search(conn, doc_id, body.goal, k=12)
        headings = services.get_headings(conn, doc_id)
    seen, out = set(), []
    for h in hits:
        if h["page"] in seen:
            continue
        seen.add(h["page"])
        section = None
        for s in headings:
            if s["page_number"] <= h["page"]:
                section = s["title"]
        out.append({"page": h["page"], "section": section, "snippet": h["text"][:220]})
        if len(out) >= 5:
            break
    return {"recommendations": out}


@router.get("/bookmarks")
def list_bookmarks(document_id: int | None = Query(default=None), user: dict = Depends(current_user)):
    """FR-38: access saved pages."""
    sql = ("SELECT b.id, b.document_id, b.page_number, b.note, d.filename FROM bookmarks b "
           "JOIN documents d ON d.id = b.document_id WHERE b.user_id = ?")
    args = [user["id"]]
    if document_id is not None:
        sql += " AND b.document_id = ?"
        args.append(document_id)
    with db() as conn:
        rows = conn.execute(sql + " ORDER BY b.document_id, b.page_number", args).fetchall()
    return {"bookmarks": [dict(r) for r in rows]}


@router.post("/documents/{doc_id}/bookmarks")
def add_bookmark(doc_id: int, body: BookmarkCreate, user: dict = Depends(current_user)):
    """FR-37: bookmark a page."""
    with db() as conn:
        doc = owned_doc(conn, doc_id, user)
        if body.page > doc["page_count"]:
            raise HTTPException(400, "Page is outside the document.")
        conn.execute(
            "INSERT INTO bookmarks (user_id, document_id, page_number, note) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, document_id, page_number) DO UPDATE SET note = excluded.note",
            (user["id"], doc_id, body.page, body.note))
        row = conn.execute("SELECT id FROM bookmarks WHERE user_id = ? AND document_id = ? AND page_number = ?",
                           (user["id"], doc_id, body.page)).fetchone()
    return {"id": row["id"], "page": body.page}


@router.delete("/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: int, user: dict = Depends(current_user)):
    with db() as conn:
        cur = conn.execute("DELETE FROM bookmarks WHERE id = ? AND user_id = ?", (bookmark_id, user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Bookmark not found.")
    return {"deleted": bookmark_id}
