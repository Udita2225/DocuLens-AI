# DocuLens AI

**Turn documents into clear insights.** An AI-powered web app that turns PDFs into interactive knowledge resources:
summaries, grounded Q&A with page references, a contextual dictionary with vocabulary quizzes,
a reading navigator, document comparison, research-paper analysis and deadline/requirement extraction.

Built from *DocuLens AI – Software Requirements Specification v1.0* (B.Tech CSE minor project). All seven modules
and all six development phases of the SRS are implemented, except the "Later" item FR-66 (PDF-to-audio).

## Quick start (Windows 11)

Prerequisites: Python 3.10+ and Node.js 18+.

**Option A, one click:** double-click `run.bat`. On the first run it creates `backend\.env` and opens it in Notepad; set
`AI_API_KEY` (see below), save, and close Notepad. It then installs everything, builds the app and opens
<http://127.0.0.1:8000> in your browser. The next runs start in seconds. (macOS/Linux: run `./run.sh` instead.)
Without a key you can still sign up, upload, read and compare PDFs; only the AI features show a "key not configured" message.

**Option B, manually:**
```powershell
# Terminal 1 - backend
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then edit .env and set AI_API_KEY
uvicorn app.main:app --reload

# Terminal 2 - frontend (development server with hot reload)
cd frontend
npm install
npm run dev                   # open http://localhost:5173
```
For a single-process setup, run `npm run build` in `frontend` once; the backend then serves the built app itself at
<http://127.0.0.1:8000>. Interactive API docs are at `/docs`.

(`run.bat` stops with a clear message if Python or Node is missing or a step fails. On macOS/Linux use
`source .venv/bin/activate` instead of `.venv\Scripts\activate`.)

### AI provider
One configurable API, as in the SRS. `backend/app/ai.py` talks to any OpenAI-compatible `/chat/completions`
endpoint, so you choose the provider in `.env`:

| Provider | AI_BASE_URL | Example AI_MODEL |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | a Llama model name |
| OpenRouter | `https://openrouter.ai/api/v1` | any listed model |
| Gemini (compat. endpoint) | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-2.0-flash` |

Free tiers are enough for a minor project. Model names change over time, so check the provider's current list.
Answers are only as good as the model you choose; use one that handles your chosen response languages well.

### OCR (optional, for scanned PDFs)
Install the Tesseract program for Windows, then `pip install pytesseract pillow`, and set `ENABLE_OCR=true` and
`TESSERACT_CMD` in `.env`. OCR runs only on pages that have no extractable text.

## What you can do

| Screen | What it does |
|---|---|
| **Dashboard** | Upload, totals, recent documents and recent questions |
| **Documents, Summary** | Category, overview, key points, page-range summaries for long files, Markdown download |
| **Documents, Ask** | Questions answered only from the document; clickable page references open the source page; "not enough evidence" when nothing relevant is found |
| **Documents, Reader** | Page reader with reading time, progress, section navigation, key pages/paragraphs, "what should I read for my goal", bookmarks, and **select any word, then Explain / Save to vocabulary** |
| **Documents, Glossary** | Difficult terms and abbreviations with page references; look up any word |
| **Documents, Research** | Problem, objectives, methodology (also in simple words), datasets, results, limitations, future scope, gaps stated by the authors, AI-suggested questions (labelled), understanding questions, references |
| **Documents, ActionLens** | Deadlines, requirements, checklist, unclear/missing information, action plan |
| **Documents, Tools** | Translate pages, tables to Excel, summary and full analysis report downloads |
| **Multi-document** | Compare documents (added/removed/changed, dates & numbers, requirements, sections), compare research papers and find shared references, ask across documents |
| **Vocabulary** | Saved terms and practice quizzes |

Every AI feature runs only when you click its button (SRS NFR-03), and results are cached so they are not paid for twice.
The language selector in the top bar controls the response language of every AI feature.

## Architecture

```
frontend/  React + Vite + CSS              backend/app/
  src/pages      Dashboard, Documents,       main.py         app, error handlers, serves built frontend
                 MultiDoc, Vocabulary,       routers/        auth, documents, knowledge (glossary/vocab),
                 Login                                       navigator, analysis (compare/research/multi-Q&A), tools
  src/components Workspace + tabs, ui        pdf_utils.py    validation, PyMuPDF extraction, optional OCR, headings
                                             retrieval.py    SQLite FTS5 (BM25) search, no vector database
                                             textproc.py     diffing, numbers, importance scoring, references
                                             ai.py           the one configurable AI API + all prompts
                                             db.py           SQLite schema     security.py  password hashing, tokens
```
Design decisions that follow the SRS constraints (section 2.5): runs on an 8 GB laptop (no local models); no vector
database (retrieval uses FTS5); pages are processed page-wise and
long documents in batches; OCR only when needed; AI-generated suggestions are labelled as such.

How a grounded answer is produced (UC-03): question, then FTS5 retrieves the best passages, then if none the app
says the document lacks the evidence (and makes **no** AI call, so nothing is invented); otherwise the AI answers only from
those passages and the pages they came from are shown as references. Document text is treated as untrusted data in
every prompt.

Comparison is computed locally (sentence alignment, number/date/amount extraction, requirement wording such as
*must / shall / required*); the AI only adds a short narrative, so exact differences still appear if the AI is down.

## Interface

The frontend uses a single hand-written stylesheet (`frontend/src/styles.css`) with design tokens at the top: a left navigation rail,
light and dark themes (follows the system; toggle in the rail), drag-and-drop upload, loading skeletons, toast messages,
a confirmation dialog for deletes, and a mobile layout with a bottom navigation bar. No UI library is used.

## Tests

```powershell
cd backend
pytest                      # 33 tests (1 needs the optional pytesseract), the AI is mocked, so no key or internet is needed
```
They cover accounts and per-user privacy, upload validation, every module, error handling when the AI fails,
scanned-PDF OCR (skipped automatically if Tesseract is not installed), and long documents. The frontend was also
exercised end to end in a headless browser (register, upload, every tab, compare, vocabulary quiz, download, mobile
width) with the AI mocked. A 300-page PDF uploads, extracts and indexes in about half a second.

## Requirements traceability (SRS v1.0)

| SRS | Status | Where |
|---|---|---|
| FR-01, 02 upload, validation | Done | `pdf_utils.validate_pdf_bytes`, `routers/documents.upload_document` |
| FR-03, 04 extraction, error reporting | Done | `pdf_utils.extract_pages` (corrupt, password-protected, empty, OCR failure) |
| FR-05 classification | Done | returned with the summary |
| FR-06, 07, 08 summary, section-wise, key points | Done | `documents.summarize` (page-range summaries; very long files are condensed, not truncated) |
| FR-09, 10, 11 Q&A with page references | Done | `documents.ask`, `retrieval.py` |
| FR-12 response language | Done | 12 languages, `config.LANGUAGES` (add more there) |
| FR-13 downloadable summaries and reports | Done | summary `.md`, full analysis report `.md` |
| FR-14 to 20 knowledge graph | Removed | Taken out on purpose because it was confusing; the rest of the app is unchanged |
| FR-21 to 30 dictionary, vocabulary, quizzes | Done | `knowledge.py`, `Glossary.jsx`, `Reader.jsx`, `Vocabulary.jsx` |
| FR-31 to 38 reading navigator | Done | `navigator.py`, `textproc.py`, `Reader.jsx` |
| FR-39 to 46 comparison | Done | `analysis.compare`, `textproc.compare_sentences`, `MultiDoc.jsx` |
| FR-47 to 57 research papers | Done | `analysis.py` (structure, analysis, references, comparison, matching references) |
| FR-58 to 62 ActionLens | Done | `tools.actions` |
| FR-63 table extraction to Excel | Done | `tools.export_tables` (PyMuPDF `find_tables`; ruled tables work best) |
| FR-64 translation | Done | `tools.translate` (up to 5 pages per request) |
| FR-65 multi-document Q&A | Done | `analysis.ask_multi` |
| FR-66 PDF-to-audio | Not implemented | marked "Later" in the SRS |
| NFR-01 to 14 | Done | chunking, on-demand AI, error handling, privacy notice, modular code, Windows setup, responsive UI |
| Section 7 data tables | Done | all 12 tables in `db.py` (+ `sessions`, `sections`, `glossary`, `analyses`, `reading_progress`) |
| Section 8 error handling | Done | each listed situation has a user-facing message; AI/network errors offer Retry |
| Section 9 security and privacy | Done | PBKDF2 password hashes, hashed session tokens, per-user ownership on every route, uploads stored under random names and never served, key only in backend `.env`, privacy notice, deletion removes the PDF and all derived data |
| UC-01 to 11, AC-01 to 14 | Done | covered by the screens above and the test-suite |

Differences from the SRS wording: the knowledge graph module (FR-14 to 20) was removed, and the user accounts that the SRS calls optional are included.

## Known limitations (read before demoing)

- **AI quality depends on your model.** Summaries, glossaries and research analysis are produced by the AI
  and can contain mistakes; the UI says so. Q&A references come from the text retrieved for the question.
- **Heading detection is heuristic** (font size, boldness, common section names). Unusual layouts may give no or extra headings.
- **Table extraction** works on text-based PDFs with ruled tables; unruled or scanned tables may not be found.
- **Very long documents:** summaries condense each page so the whole document is covered; the glossary
  samples every page and research analysis uses the opening, the closing parts and a sample of the middle (a note is
  shown when text was left out); ActionLens reads the first 8 batches (about 100k characters). Limits are in `config.py`.
- **Comparison** is sentence based; heavily re-worded documents show many "added/removed" pairs rather than "changed".
- **Login throttling** is kept in memory and resets when the server restarts; this is a student project, not hardened for the public internet.
- Multi-language quality, especially for Indian languages, depends on the chosen AI model.

## Roadmap (SRS section 12)
PDF-to-audio (e.g. browser speech synthesis or a TTS API on the extracted page text), more languages, semantic search
(embeddings on top of the existing chunks), better chart understanding, advanced citation matching, more export formats.
