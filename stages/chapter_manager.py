"""
stages/chapter_manager.py

Handles Supabase interactions for the chapter generation stage and
enforces per-chapter gating logic.

Gating rules (per chapter):
  - chapter_notes_status = 'yes'             → wait for notes (pause)
  - chapter_notes_status = 'no_notes_needed' → proceed
  - chapter_notes_status = 'no' / empty      → pause
"""
from __future__ import annotations

import logging
from typing import Any

from db.supabase_client import get_client
from config.settings import NOTES_NO_NOTES_NEEDED, NOTES_YES

logger = logging.getLogger(__name__)


# ─── Chapter CRUD ────────────────────────────────────────────────────────────

def upsert_chapter(
    book_id: str,
    chapter_number: int,
    chapter_title: str,
    content: str,
    chapter_notes: str = "",
    chapter_notes_status: str = "no",
    version: int = 1,
) -> dict[str, Any]:
    """
    Insert or update a chapter row. If a row with (book_id, chapter_number)
    already exists it is updated; otherwise inserted.
    """
    sb = get_client()

    existing_result = (
        sb.table("chapters")
        .select("id, version")
        .eq("book_id", book_id)
        .eq("chapter_number", chapter_number)
        .limit(1)
        .execute()
    )
    existing_rows = existing_result.data or []

    payload: dict[str, Any] = {
        "book_id": book_id,
        "chapter_number": chapter_number,
        "title": chapter_title,
        "content": content,
        "chapter_notes": chapter_notes,
        "chapter_notes_status": chapter_notes_status,
        "status": "generated",
        "version": version,
    }

    if existing_rows:
        existing = existing_rows[0]
        payload["version"] = existing["version"] + 1
        result = (
            sb.table("chapters")
            .update(payload)
            .eq("id", existing["id"])
            .execute()
        )
        logger.info("Updated Chapter %d (v%d).", chapter_number, payload["version"])
    else:
        result = sb.table("chapters").insert(payload).execute()
        logger.info("Inserted Chapter %d.", chapter_number)

    return result.data[0]


def get_chapter(book_id: str, chapter_number: int) -> dict[str, Any] | None:
    """Fetch a chapter row by (book_id, chapter_number). Returns None if not found."""
    sb = get_client()
    result = (
        sb.table("chapters")
        .select("*")
        .eq("book_id", book_id)
        .eq("chapter_number", chapter_number)
        .limit(1)
        .execute()
    )
    rows = result.data or []
    return rows[0] if rows else None


def get_all_chapters(book_id: str) -> list[dict[str, Any]]:
    """Return all chapters for a book ordered by chapter_number."""
    sb = get_client()
    result = (
        sb.table("chapters")
        .select("*")
        .eq("book_id", book_id)
        .order("chapter_number")
        .execute()
    )
    return result.data or []


def update_chapter_status(book_id: str, chapter_number: int, status: str) -> None:
    """Set the 'status' field on a chapter row."""
    sb = get_client()
    sb.table("chapters").update({"status": status}).match(
        {"book_id": book_id, "chapter_number": chapter_number}
    ).execute()


# ─── Gating Logic ────────────────────────────────────────────────────────────

def check_chapter_gate(
    chapter_number: int,
    chapter_notes_status: str,
    chapter_notes: str = "",
) -> tuple[bool, str]:
    """
    Evaluate whether a chapter can be generated / accepted.

    Returns:
        (True, "")       → proceed (generate or accept this chapter)
        (False, reason)  → pause pipeline for this chapter
    """
    status = (chapter_notes_status or "").strip().lower()

    if status == NOTES_NO_NOTES_NEEDED:
        return True, ""
    elif status == NOTES_YES:
        if chapter_notes.strip():
            # Notes are present — use them during generation, then proceed
            return True, ""
        return False, (
            f"Chapter {chapter_number}: status='yes' but no notes provided yet. "
            "Add 'chapter_notes' and re-run."
        )
    else:
        return False, (
            f"Chapter {chapter_number}: chapter_notes_status='{status}'. "
            "Set to 'no_notes_needed' to proceed or 'yes' to supply notes."
        )


def get_chapter_notes_from_input(
    chapter_number: int,
    chapter_notes_map: dict[int, dict[str, str]],
) -> tuple[str, str]:
    """
    Look up per-chapter notes and status from the parsed Excel input map.

    Returns (notes_text, notes_status).
    """
    data = chapter_notes_map.get(chapter_number, {})
    return data.get("notes", ""), data.get("status", "no")
