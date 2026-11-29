"""Pure text-processing helpers (no database, no AI): sentences, numbers, diffing,
importance scoring, reference extraction. Unit-tested directly."""
import math
import re
from collections import Counter
from difflib import SequenceMatcher

from . import config
from .pdf_utils import chunk_text
from .retrieval import STOPWORDS

WORD = re.compile(r"[A-Za-z][A-Za-z'\-]{2,}")
STOP = STOPWORDS | {"also", "such", "may", "will", "has", "have", "had", "not", "any", "all", "can", "one", "two"}
CUE_WORDS = re.compile(
    r"\b(must|shall|important|conclusion|conclude|deadline|required|requirement|note|key|significant|"
    r"therefore|in summary|objective|aim|result)\b", re.IGNORECASE)
CUE_SECTION = re.compile(r"abstract|summary|conclusion|result|introduction|objective|overview", re.IGNORECASE)


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def reading_time(pages: list[tuple[int, str]]) -> dict:
    words = sum(len(t.split()) for _, t in pages)
    return {"words": words, "minutes": max(1, round(words / config.READING_WPM)) if words else 0}


def _tokens(text: str) -> list[str]:
    return [w.lower() for w in WORD.findall(text) if w.lower() not in STOP]


def important_pages(pages: list[tuple[int, str]], headings: list[dict], top: int = 5) -> list[dict]:
    """Heuristic page importance: distinctive-term (tf-idf) density plus bonuses for key sections (FR-33)."""
    toks = {n: _tokens(t) for n, t in pages}
    n_pages = len(pages)
    df: Counter = Counter()
    for t in toks.values():
        df.update(set(t))
    key_pages = {h["page_number"]: h["title"] for h in headings if CUE_SECTION.search(h["title"])}
    scored = []
    for n, text in pages:
        c = Counter(toks[n])
        if not c:
            continue
        weights = sorted((cnt * math.log((n_pages + 1) / (df[w] + 0.5) + 1) for w, cnt in c.items()), reverse=True)[:15]
        score = sum(weights) / math.sqrt(len(toks[n]) + 1)
        reason = "Dense in distinctive terms"
        if n in key_pages:
            score *= 1.25
            reason = f"Contains section: {key_pages[n]}"
        if CUE_WORDS.search(text):
            score *= 1.1
        scored.append((score, n, text, reason))
    scored.sort(key=lambda x: -x[0])
    return [{"page": n, "reason": reason, "snippet": collapse(text)[:200]} for _, n, text, reason in scored[:top]]


def important_paragraphs(pages: list[tuple[int, str]], top: int = 5) -> list[dict]:
    freq: Counter = Counter()
    for _, t in pages:
        freq.update(_tokens(t))
    key_terms = {w for w, _ in freq.most_common(40)}
    scored = []
    for n, text in pages:
        for chunk in chunk_text(text, 600):
            if len(chunk) < 60:
                continue
            toks = _tokens(chunk)
            if not toks:
                continue
            score = sum(1 for w in toks if w in key_terms) / math.sqrt(len(toks)) + 2 * len(CUE_WORDS.findall(chunk))
            scored.append((score, n, chunk))
    scored.sort(key=lambda x: -x[0])
    return [{"page": n, "text": chunk} for _, n, chunk in scored[:top]]


# ------------------------------------------------------------------ sentences & numbers

_SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"“(\[])')


def split_sentences(pages: list[tuple[int, str]]) -> list[tuple[str, int]]:
    """[(sentence, page)] — paragraphs first, then sentence boundaries; very short fragments dropped."""
    out = []
    for n, text in pages:
        for para in re.split(r"\n\s*\n", text):
            para = collapse(para)
            if not para:
                continue
            for s in _SENT_SPLIT.split(para):
                s = s.strip()
                if len(s) >= 15:
                    out.append((s, n))
    return out


_MONTHS = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
NUMBER_RE = re.compile(
    rf"\b\d{{1,2}}[/\-.]\d{{1,2}}[/\-.]\d{{2,4}}\b"                  # 12/03/2026
    rf"|\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTHS}\.?,?\s+\d{{4}}\b"     # 30 November 2026
    rf"|\b{_MONTHS}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b"     # November 30, 2026
    rf"|(?:[$₹€£]|Rs\.?|INR|USD)\s?\d[\d,]*(?:\.\d+)?"                # amounts
    rf"|\b\d[\d,]*(?:\.\d+)?\s?%"                                     # percentages
    rf"|\b\d[\d,]*(?:\.\d+)?\b",                                      # plain numbers
    re.IGNORECASE)
REQUIREMENT_RE = re.compile(
    r"\b(must|shall|required|requires?|mandatory|should|eligible|eligibility|only if|provided that|unless|"
    r"no later than|at least|at most|minimum|maximum)\b", re.IGNORECASE)


def extract_numbers(text: str) -> list[str]:
    return [m.group(0).strip().lower() for m in NUMBER_RE.finditer(text)]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def numeric_difference(before: str, after: str) -> dict | None:
    a, b = Counter(extract_numbers(before)), Counter(extract_numbers(after))
    removed, added = list((a - b).elements()), list((b - a).elements())
    if not removed and not added:
        return None
    return {"before": removed, "after": added}


def compare_sentences(a: list[tuple[str, int]], b: list[tuple[str, int]], cap: int = 100) -> dict:
    """Sentence-level diff of document A (base) against B (FR-40..FR-43, FR-46)."""
    na, nb = [_norm(s) for s, _ in a], [_norm(s) for s, _ in b]
    sm = SequenceMatcher(None, na, nb, autojunk=False)
    added, removed, changed = [], [], []

    def item(sent):
        return {"text": sent[0], "page": sent[1], "requirement": bool(REQUIREMENT_RE.search(sent[0]))}

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        left, right = list(range(i1, i2)), list(range(j1, j2))
        if tag == "replace":
            used_right = set()
            for i in left:
                best, best_ratio = None, 0.0
                for j in right:
                    if j in used_right:
                        continue
                    r = SequenceMatcher(None, na[i], nb[j]).ratio()
                    if r > best_ratio:
                        best, best_ratio = j, r
                if best is not None and best_ratio >= 0.5:
                    used_right.add(best)
                    changed.append({
                        "before": item(a[i]), "after": item(b[best]),
                        "numeric": numeric_difference(a[i][0], b[best][0]),
                        "requirement": bool(REQUIREMENT_RE.search(a[i][0] + " " + b[best][0])),
                    })
                else:
                    removed.append(item(a[i]))
            added.extend(item(b[j]) for j in right if j not in used_right)
        elif tag == "delete":
            removed.extend(item(a[i]) for i in left)
        elif tag == "insert":
            added.extend(item(b[j]) for j in right)

    return {
        "similarity": round(sm.ratio(), 3),
        "added": added[:cap], "removed": removed[:cap], "changed": changed[:cap],
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed)},
        "numeric_changes": [c for c in changed if c["numeric"]][:cap],
        "requirement_changes": (
            [{"type": "added", **x} for x in added if x["requirement"]]
            + [{"type": "removed", **x} for x in removed if x["requirement"]]
            + [{"type": "changed", **c["after"], "before_text": c["before"]["text"]} for c in changed if c["requirement"]]
        )[:cap],
    }


def compare_headings(a: list[dict], b: list[dict]) -> dict:
    ta = {_norm(h["title"]): h for h in a}
    tb = {_norm(h["title"]): h for h in b}
    return {
        "sections_added": [{"title": h["title"], "page": h["page_number"]} for k, h in tb.items() if k not in ta],
        "sections_removed": [{"title": h["title"], "page": h["page_number"]} for k, h in ta.items() if k not in tb],
    }


# ------------------------------------------------------------------ references (FR-51, FR-57)

_REF_HEAD = re.compile(r"^\s*(?:\d+\.?\s*)?(references|bibliography|works cited)\s*:?\s*$", re.IGNORECASE)
_BRACKET = re.compile(r"^\s*\[\d+\]")
_NUMDOT = re.compile(r"^\s*\d{1,3}[.)]\s+\S")
_AUTHOR_START = re.compile(r"^[A-Z][A-Za-z'\-]+,\s+(?:[A-Z]\.|[A-Z][a-z]+)")
_YEAR = re.compile(r"\b(19|20)\d{2}\b")


def split_references(pages: list[tuple[int, str]]) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Return (body_pages, reference_lines[(page, line)]). Uses the LAST 'References' heading line."""
    lines = [(n, ln) for n, t in pages for ln in t.splitlines()]
    idx = None
    for i, (_, ln) in enumerate(lines):
        if _REF_HEAD.match(ln):
            idx = i
    if idx is None:
        return pages, []
    ref_lines = lines[idx + 1:]
    cut_page, cut_line = lines[idx]
    body = []
    for n, t in pages:
        if n < cut_page:
            body.append((n, t))
        elif n == cut_page:
            kept = []
            for ln in t.splitlines():
                if _REF_HEAD.match(ln):
                    break
                kept.append(ln)
            body.append((n, "\n".join(kept)))
    return body, ref_lines


def extract_references(pages: list[tuple[int, str]]) -> list[dict]:
    _, lines = split_references(pages)
    lines = [(n, ln.strip()) for n, ln in lines]
    if not any(ln for _, ln in lines):
        return []
    if sum(1 for _, ln in lines if _BRACKET.match(ln)) >= 2:
        starts = lambda prev, ln: bool(_BRACKET.match(ln))          # noqa: E731
    elif sum(1 for _, ln in lines if _NUMDOT.match(ln)) >= 2:
        starts = lambda prev, ln: bool(_NUMDOT.match(ln))           # noqa: E731
    else:
        def starts(prev, ln):
            if not ln:
                return False
            if _AUTHOR_START.match(ln) and (not prev or prev.rstrip().endswith(".") or _YEAR.search(prev)):
                return True
            return False
    entries, cur, cur_page, prev = [], [], None, ""
    for n, ln in lines:
        if not ln:
            if cur and not prev.strip():  # blank-line separation fallback
                pass
            prev = ln
            continue
        if starts(prev, ln) or (not cur):
            if cur:
                entries.append((cur_page, " ".join(cur)))
            cur, cur_page = [ln], n
        else:
            cur.append(ln)
        prev = ln
    if cur:
        entries.append((cur_page, " ".join(cur)))
    return [{"page": p, "text": collapse(t)} for p, t in entries if len(t) > 25][:300]


def match_references(papers: list[dict], threshold: float = 0.85) -> list[dict]:
    """papers = [{id, filename, references:[{page,text}]}] -> references appearing in 2+ papers."""
    matches = []
    for i in range(len(papers)):
        for j in range(i + 1, len(papers)):
            a, b = papers[i], papers[j]
            nb = [(r, re.sub(r"[^a-z0-9]", "", r["text"].lower())) for r in b["references"]]
            for ra in a["references"]:
                na = re.sub(r"[^a-z0-9]", "", ra["text"].lower())
                if not na:
                    continue
                for rb, nbb in nb:
                    if nbb and SequenceMatcher(None, na, nbb).ratio() >= threshold:
                        matches.append({
                            "reference": ra["text"],
                            "papers": [{"document_id": a["id"], "filename": a["filename"], "page": ra["page"]},
                                       {"document_id": b["id"], "filename": b["filename"], "page": rb["page"]}],
                        })
                        break
    return matches
