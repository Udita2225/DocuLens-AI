from fastapi import Header, HTTPException

from . import security
from .db import db


def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    th = security.token_hash(authorization[7:].strip())
    with db() as conn:
        row = conn.execute(
            "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ? AND s.expires_at > datetime('now')", (th,)
        ).fetchone()
    if not row:
        raise HTTPException(401, "Session expired. Please sign in again.")
    return {"id": row["id"], "email": row["email"]}


def owned_doc(conn, doc_id: int, user: dict):
    """Return the document row only if it belongs to the user (SRS 9: authorized users only)."""
    row = conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    return row


def doc_dict(row) -> dict:
    return {
        "id": row["id"], "filename": row["filename"], "page_count": row["page_count"],
        "status": row["status"], "used_ocr": bool(row["used_ocr"]), "created_at": row["created_at"],
    }
