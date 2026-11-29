"""Lightweight document retrieval using SQLite FTS5 (no vector DB, per SRS 2.5)."""
import re
import sqlite3

from . import config

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "of", "in", "on", "at", "to", "for", "and",
    "or", "but", "with", "by", "from", "as", "that", "this", "these", "those", "it", "its", "what", "which",
    "who", "whom", "how", "why", "when", "where", "do", "does", "did", "can", "could", "should", "would",
    "about", "into", "than", "then", "there", "their", "they", "you", "your", "me", "my", "i", "we", "our",
    "tell", "explain", "give", "please", "document", "pdf",
}


def index_document(conn: sqlite3.Connection, document_id: int, page_chunks: list[tuple[int, str]]) -> None:
    conn.executemany(
        "INSERT INTO chunks_fts (text, document_id, page_number) VALUES (?, ?, ?)",
        [(text, document_id, page) for page, text in page_chunks],
    )


def delete_index(conn: sqlite3.Connection, document_id: int) -> None:
    conn.execute("DELETE FROM chunks_fts WHERE document_id = ?", (document_id,))


def query_terms(question: str) -> list[str]:
    words = re.findall(r"[\w\-]+", question.lower(), flags=re.UNICODE)
    terms = [w for w in words if w not in STOPWORDS and len(w) > 1]
    return list(dict.fromkeys(terms))[:20]


def _match_expr(terms: list[str]) -> str:
    return " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)


def search(conn: sqlite3.Connection, document_id: int, question: str, k: int | None = None) -> list[dict]:
    """Top-k chunks [{page, text}] ranked by BM25. Empty list means no relevant evidence."""
    return [{"page": r["page"], "text": r["text"]} for r in search_multi(conn, [document_id], question, k)]


def search_multi(conn: sqlite3.Connection, document_ids: list[int], question: str, k: int | None = None) -> list[dict]:
    """Top-k chunks across several documents: [{document_id, page, text}]."""
    k = k or config.TOP_K_CHUNKS
    terms = query_terms(question)
    if not terms or not document_ids:
        return []
    marks = ",".join("?" for _ in document_ids)
    rows = conn.execute(
        f"SELECT document_id, page_number, text FROM chunks_fts "
        f"WHERE chunks_fts MATCH ? AND document_id IN ({marks}) ORDER BY bm25(chunks_fts) LIMIT ?",
        (_match_expr(terms), *document_ids, k),
    ).fetchall()
    return [{"document_id": int(r["document_id"]), "page": int(r["page_number"]), "text": r["text"]} for r in rows]
