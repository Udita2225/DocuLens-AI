import re
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from .. import config, security
from ..db import db
from ..deps import current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_failures: dict[str, deque] = defaultdict(deque)   # simple in-memory login throttle


class Credentials(BaseModel):
    email: str
    password: str


def _issue_token(conn, user_id: int) -> str:
    token = security.new_token()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, datetime('now', ?))",
        (security.token_hash(token), user_id, f"+{config.SESSION_DAYS} days"))
    conn.execute("DELETE FROM sessions WHERE expires_at <= datetime('now')")
    return token


@router.post("/register")
def register(c: Credentials):
    email = c.email.strip().lower()
    if not _EMAIL.match(email) or len(email) > 254:
        raise HTTPException(400, "Please enter a valid email address.")
    if len(c.password) < config.MIN_PASSWORD_LEN:
        raise HTTPException(400, f"Password must be at least {config.MIN_PASSWORD_LEN} characters.")
    with db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists.")
        uid = conn.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)",
                           (email, security.hash_password(c.password))).lastrowid
        token = _issue_token(conn, uid)
    return {"token": token, "user": {"id": uid, "email": email}}


@router.post("/login")
def login(c: Credentials):
    email = c.email.strip().lower()
    now = time.time()
    q = _failures[email]
    while q and now - q[0] > config.LOGIN_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= config.MAX_LOGIN_FAILURES:
        raise HTTPException(429, "Too many failed attempts. Please try again in a few minutes.")
    with db() as conn:
        row = conn.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
        ok = security.verify_password(c.password, row["password_hash"]) if row else False
        if not ok:
            q.append(now)
            raise HTTPException(401, "Incorrect email or password.")
        q.clear()
        token = _issue_token(conn, row["id"])
    return {"token": token, "user": {"id": row["id"], "email": email}}


@router.post("/logout")
def logout(user: dict = Depends(current_user), authorization: str | None = Header(default=None)):
    """Revoke the session token used for this request."""
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (security.token_hash(authorization[7:].strip()),))
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {"user": user}
