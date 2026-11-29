import json
import os
import tempfile

import pymupdf
import pytest

# Isolated data dir + fake AI key, set before the app is imported
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["AI_API_KEY"] = "test-key"

from fastapi.testclient import TestClient  # noqa: E402

from app import ai, main  # noqa: E402

# ----------------------------------------------------------------------------- PDF builders


def make_pdf(pages) -> bytes:
    """pages: list of pages; a page is a str or a list of ('h'|'p', text) items."""
    doc = pymupdf.open()
    for page_spec in pages:
        page = doc.new_page()
        items = [("p", page_spec)] if isinstance(page_spec, str) else page_spec
        y = 60
        for kind, text in items:
            if kind == "h":
                page.insert_text((50, y + 16), text, fontsize=18, fontname="hebo")
                y += 40
            else:
                height = 14 * (len(text) // 80 + 2)
                page.insert_textbox(pymupdf.Rect(50, y, 550, y + height), text, fontsize=11)
                y += height + 12
    data = doc.tobytes()
    doc.close()
    return data


def make_table_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    x0, y0, cw, rh = 60, 80, 120, 30
    rows = [["Item", "Qty", "Price"], ["Pen", "10", "5"], ["Book", "2", "120"], ["Bag", "1", "800"]]
    for i in range(len(rows) + 1):
        page.draw_line((x0, y0 + i * rh), (x0 + 3 * cw, y0 + i * rh))
    for j in range(4):
        page.draw_line((x0 + j * cw, y0), (x0 + j * cw, y0 + len(rows) * rh))
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            page.insert_text((x0 + j * cw + 8, y0 + i * rh + 20), cell, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


# ----------------------------------------------------------------------------- fake AI

def fake_ai(messages, **kwargs):
    text = messages[-1]["content"]
    tag = text.split("TASK:")[1].split("\n")[0].strip() if "TASK:" in text else ""
    j = json.dumps
    if tag == "summary_batch":
        return "Batch summary."
    if tag == "summary":
        return j({"category": "Report", "summary": "Test summary.", "key_points": ["a", "b"]})
    if tag in ("qa", "qa_multi"):
        return "Answer from excerpts (p. 1)."
    if tag == "glossary":
        return j({"terms": [
            {"term": "photosynthesis", "kind": "technical", "meaning": "Making food from light", "expansion": None},
            {"term": "ATP", "kind": "abbreviation", "meaning": "Cell energy molecule", "expansion": "Adenosine triphosphate"}]})
    if tag == "explain_term":
        return j({"meaning": "A process.", "contextual_meaning": "In this text, how plants feed.",
                  "expansion": None, "translation": "प्रकाश संश्लेषण", "synonyms": ["synthesis"],
                  "antonyms": [], "related_terms": ["chlorophyll"], "examples": ["Plants do photosynthesis."]})
    if tag == "quiz":
        return j({"questions": [
            {"question": "What is photosynthesis?", "options": ["a", "b", "c", "d"], "answer_index": 1, "explanation": "x"},
            {"question": "bad one", "options": ["a", "b"], "answer_index": 0, "explanation": "x"}]})
    if tag == "compare":
        return j({"overall": "They differ in deadlines.", "key_differences": ["Deadline moved"],
                  "conclusion_comparison": "Same conclusion."})
    if tag == "research":
        return j({"looks_like_research_paper": True, "title": "A Study", "research_problem": "Problem X",
                  "abstract": "Abs", "objectives": ["o1"], "literature_review": "lit", "methodology": "Survey method",
                  "methodology_simple": "They asked people.", "datasets": ["DS1"], "results": "It works",
                  "limitations": ["small sample"], "future_scope": ["bigger sample"],
                  "research_gaps_stated": ["no long-term data"], "suggested_questions": ["What about X?"],
                  "understanding_questions": [{"question": "Q?", "answer": "A."}]})
    if tag == "research_compare":
        return j({"methodologies": [{"paper": "p1", "summary": "m1"}], "datasets": [], "findings": [],
                  "similarities": ["both empirical"], "differences": ["sample size"], "overall": "Similar."})
    if tag == "actions":
        return j({"deadlines": [{"date": "30 November 2026", "description": "Submit report", "page": "1"}],
                  "requirements": [{"text": "Students must submit 3 reports", "page": 1}],
                  "checklist": [{"task": "Write report", "page": 1}]})
    if tag == "action_plan":
        return j({"unclear_or_missing": ["Submission format not stated"],
                  "action_plan": [{"step": 1, "task": "Write report", "due": "30 November 2026", "priority": "high"}]})
    if tag == "translate":
        return "अनुवादित पाठ"
    return "{}"


@pytest.fixture(autouse=True)
def mock_ai(monkeypatch):
    monkeypatch.setattr(ai, "chat", fake_ai)


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


_counter = {"n": 0}


@pytest.fixture()
def auth(client):
    """Register a fresh user; returns (headers, user)."""
    _counter["n"] += 1
    email = f"user{_counter['n']}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user"]


@pytest.fixture()
def upload(client, auth):
    def _upload(pages, name="doc.pdf", headers=None):
        r = client.post("/api/documents", headers=headers or auth[0],
                        files={"file": (name, make_pdf(pages), "application/pdf")})
        assert r.status_code == 200, r.text
        return r.json()
    return _upload


BIO_PAGES = [
    [("h", "Introduction"),
     ("p", "Plants perform photosynthesis using chlorophyll and sunlight. The submission deadline is "
           "30 November 2026. Students must submit 3 reports before the deadline.")],
    [("h", "Results"),
     ("p", "The experiment shows that photosynthesis rates increase with sunlight. ATP is produced during "
           "the light reactions. Late work is penalised by 10% per day.")],
    [("h", "Conclusion"),
     ("p", "In conclusion, light intensity is the key driver of photosynthesis in the tested plants.")],
]
