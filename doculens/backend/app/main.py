from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import ai, config
from .db import init_db
from .pdf_utils import PDFError
from .routers import analysis, auth, documents, knowledge, navigator, tools


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="DocuLens AI", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ai.AIError)
async def ai_error_handler(_: Request, exc: ai.AIError):
    return JSONResponse(status_code=502, content={"detail": str(exc), "retryable": True})


@app.exception_handler(PDFError)
async def pdf_error_handler(_: Request, exc: PDFError):
    return JSONResponse(status_code=400, content={"detail": str(exc), "retryable": False})


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_configured": bool(config.AI_API_KEY), "ocr_enabled": config.ENABLE_OCR}


@app.get("/api/languages")
def languages():
    return {"languages": config.LANGUAGES}


for module in (auth, documents, knowledge, navigator, analysis, tools):
    app.include_router(module.router)

# Serve the built React app when present (npm run build), so one command runs everything.
if (config.STATIC_DIR / "index.html").exists():
    app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="frontend")
