import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "doculens.db"))
# If the React app has been built (npm run build), the backend serves it too.
STATIC_DIR = Path(os.getenv("STATIC_DIR", BASE_DIR.parent / "frontend" / "dist"))

AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
if AI_API_KEY.lower() in {"your-key-here", "your_key_here", "changeme"}:   # untouched .env.example placeholder
    AI_API_KEY = ""
AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
ENABLE_OCR = os.getenv("ENABLE_OCR", "false").lower() == "true"
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

SESSION_DAYS = int(os.getenv("SESSION_DAYS", "7"))
MIN_PASSWORD_LEN = 8
MAX_LOGIN_FAILURES = 10          # per email, per LOGIN_WINDOW_SECONDS
LOGIN_WINDOW_SECONDS = 600

# Chunking / retrieval / AI limits (kept small for an 8 GB laptop and API context limits)
CHUNK_CHARS = 1000
TOP_K_CHUNKS = 6
SUMMARY_BATCH_CHARS = 12000
MAX_SUMMARY_BATCHES = 12
MAX_ACTION_BATCHES = 8
CONTEXT_CHARS = 14000            # single-call context budget for glossary/research
MAX_COMPARE_SENTENCES = 3000     # per document
MAX_COMPARE_DOCS = 5
MAX_TRANSLATE_PAGES = 5
READING_WPM = 200

LANGUAGES = [
    "English", "Hindi", "Bengali", "Tamil", "Telugu", "Marathi", "Gujarati",
    "Punjabi", "Urdu", "Spanish", "French", "German",
]

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
