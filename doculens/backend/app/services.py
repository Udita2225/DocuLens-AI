"""Database-aware helpers shared by the routers."""
import json
import re

from . import config


def get_pages(conn, doc_id: int) -> list[tuple[int, str]]:
    return [(r["page_number"], r["text"]) for r in conn.execute(
        "SELECT page_number, text FROM document_pages WHERE document_id = ? ORDER BY page_number", (doc_id,))]


def get_headings(conn, doc_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT title, page_number, level FROM sections WHERE document_id = ? ORDER BY page_number, id", (doc_id,))]


def get_analysis(conn, doc_id: int, kind: str, language: str):
    row = conn.execute("SELECT content FROM analyses WHERE document_id = ? AND kind = ? AND language = ?",
                       (doc_id, kind, language)).fetchone()
    return json.loads(row["content"]) if row else None


def save_analysis(conn, doc_id: int, kind: str, language: str, content: dict) -> None:
    conn.execute(
        "INSERT INTO analyses (document_id, kind, language, content) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(document_id, kind, language) DO UPDATE SET content = excluded.content, created_at = CURRENT_TIMESTAMP",
        (doc_id, kind, language, json.dumps(content)))


def build_batches(pages: list[tuple[int, str]], size: int | None = None) -> list[tuple[str, str]]:
    """Group pages into (page_range, text) batches of about `size` characters."""
    size = size or config.SUMMARY_BATCH_CHARS
    batches, buf, start, last, used = [], [], None, None, 0

    def flush():
        label = str(start) if start == last else f"{start}-{last}"
        batches.append((label, "\n\n".join(buf)))

    for num, text in pages:
        if not text.strip():
            continue
        if buf and used + len(text) > size:
            flush()
            buf, start, used = [], None, 0
        if start is None:
            start = num
        buf.append(f"[Page {num}]\n{text}")
        used += len(text)
        last = num
    if buf:
        flush()
    return batches


def _take(pages, budget):
    out, used = [], 0
    for n, t in pages:
        if used >= budget:
            break
        t = t[: budget - used]
        out.append((n, t))
        used += len(t)
    return out


def build_context(pages: list[tuple[int, str]], max_chars: int, mode: str = "spread") -> tuple[str, bool]:
    """Fit document text into an AI call. Returns (text with [Page N] markers, truncated?).
    'spread' samples every page; 'headtail' keeps the start and end (abstract + conclusions) plus a middle sample."""
    pages = [(n, t) for n, t in pages if t.strip()]
    total = sum(len(t) for _, t in pages)
    fmt = lambda ps: "\n\n".join(f"[Page {n}]\n{t}" for n, t in ps)  # noqa: E731
    if total <= max_chars:
        return fmt(pages), False
    if mode == "headtail":
        head = _take(pages, int(max_chars * 0.45))
        rest = pages[len(head):]
        tail_rev = _take(list(reversed(rest)), int(max_chars * 0.30))
        pool = rest[: len(rest) - len(tail_rev)]
        mid_budget = int(max_chars * 0.25)
        mid = []
        if pool:
            count = max(1, min(len(pool), mid_budget // 300))
            step = len(pool) / count
            per = max(150, mid_budget // count)
            mid = [(pool[int(i * step)][0], pool[int(i * step)][1][:per]) for i in range(count)]
        chosen = sorted(head + mid + list(reversed(tail_rev)), key=lambda x: x[0])
    else:
        per = max(200, max_chars // max(1, len(pages)))
        chosen = [(n, t[:per]) for n, t in pages]
    return fmt(chosen), True


def find_term(pages: list[tuple[int, str]], term: str, limit: int = 5) -> list[dict]:
    """Pages where `term` occurs, with a surrounding snippet (used for page references, FR-20/30)."""
    t = term.lower().strip()
    out = []
    if not t:
        return out
    for n, text in pages:
        i = text.lower().find(t)
        if i >= 0:
            s = max(0, i - 80)
            out.append({"page": n, "snippet": re.sub(r"\s+", " ", text[s:i + len(t) + 120]).strip()})
            if len(out) >= limit:
                break
    return out


def to_int(value, default=None):
    try:
        return int(str(value).strip().lstrip("pP.").strip())
    except (ValueError, TypeError):
        return default


def clean_str(value, limit: int = 600) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()[:limit] if value is not None else ""


def clean_list(value, limit: int = 30, item_limit: int = 400) -> list[str]:
    if not isinstance(value, list):
        return []
    return [clean_str(v, item_limit) for v in value if clean_str(v, item_limit)][:limit]
