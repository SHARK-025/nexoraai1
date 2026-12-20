from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
POLICIES_DIR = BASE_DIR / "policies"
WORKFLOWS_DIR = BASE_DIR / "workflows"

# Load backend/.env or root .env if present
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(BASE_DIR / ".env")

DB_PATH = Path(os.getenv("FLOWSENSE_DB_PATH", str(BACKEND_DIR / "flowsense.db")))
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

# Primary LLM: Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "15"))

# Secondary LLM: Gemini (optional)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001").strip()

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
    ).split(",")
    if origin.strip()
]

ALLOW_VERCEL_PREVIEWS = os.getenv("ALLOW_VERCEL_PREVIEWS", "true").lower() == "true"
