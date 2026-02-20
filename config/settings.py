"""
config/settings.py
Loads all environment variables from .env and exposes them as constants.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
load_dotenv(Path(__file__).parent.parent / ".env")

# ─── Supabase ────────────────────────────────────────────────────────────────
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

# ─── Gemini ──────────────────────────────────────────────────────────────────
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# ─── Groq (fallback / alternative LLM) ──────────────────────────────────────
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# Which provider to use: "gemini" or "groq"
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "groq")

# ─── SMTP Notifications ──────────────────────────────────────────────────────
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER: str = os.getenv("SMTP_USER", "")
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
NOTIFY_EMAIL: str = os.getenv("NOTIFY_EMAIL", "")

# ─── MS Teams ────────────────────────────────────────────────────────────────
TEAMS_WEBHOOK_URL: str = os.getenv("TEAMS_WEBHOOK_URL", "")

# ─── File Paths ──────────────────────────────────────────────────────────────
INPUT_FILE: str = os.getenv("INPUT_FILE", "input.xlsx")
OUTPUT_DIR: str = os.getenv("OUTPUT_DIR", "output")

# ─── Pipeline State Constants ────────────────────────────────────────────────
STATE_PENDING             = "pending"
STATE_OUTLINE_PENDING     = "outline_pending"
STATE_OUTLINE_REVIEW      = "outline_review"
STATE_CHAPTERS_IN_PROGRESS = "chapters_in_progress"
STATE_COMPILATION         = "compilation"
STATE_DONE                = "done"
STATE_PAUSED              = "paused"

# Notes status values
NOTES_YES            = "yes"
NOTES_NO             = "no"
NOTES_NO_NOTES_NEEDED = "no_notes_needed"
