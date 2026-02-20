"""
stages/outline_manager.py

Handles all Supabase interactions for the outline stage and enforces
the gating logic defined in the project spec.

Gating rules:
  1. Only generate an outline if 'notes_on_outline_before' is non-empty.
  2. After generation, check 'status_outline_notes':
       - 'yes'             → wait for notes (pause pipeline)
       - 'no_notes_needed' → proceed to chapter generation
       - 'no' / empty      → pause pipeline
"""
from __future__ import annotations

import logging
from typing import Any

from db.supabase_client import get_client
from config.settings import (
    NOTES_NO_NOTES_NEEDED,
    NOTES_YES,
    STATE_OUTLINE_REVIEW,
    STATE_PAUSED,
)

logger = logging.getLogger(__name__)


# ─── Book CRUD ───────────────────────────────────────────────────────────────

def upsert_book(book_data: dict[str, Any]) -> dict[str, Any]:
    """
    Insert or update a book row identified by title.
    Returns the full book row from Supabase.
    """
    sb = get_client()
    title = book_data["title"]

    existing_result = (
        sb.table("books")
        .select("*")
        .eq("title", title)
        .limit(1)
        .execute()
    )
    existing_rows = existing_result.data or []

    if existing_rows:
        existing = existing_rows[0]
        update_payload = {k: v for k, v in book_data.items() if v != ""}
        result = (
            sb.table("books")
            .update(update_payload)
            .eq("id", existing["id"])
            .execute()
        )
        row = result.data[0]
        logger.info("Updated book row for '%s' (id=%s).", title, row["id"])
    else:
        result = sb.table("books").insert(book_data).execute()
        row = result.data[0]
        logger.info("Inserted new book row for '%s' (id=%s).", title, row["id"])

    return row


def get_book_by_title(title: str) -> dict[str, Any] | None:
    """Fetch a book row by title. Returns None if not found."""
    sb = get_client()
    result = (
        sb.table("books")
        .select("*")
        .eq("title", title)
        .limit(1)
        .execute()
    )
    rows = result.data or []
    return rows[0] if rows else None


def update_book(book_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Partial update of a book row by ID."""
    sb = get_client()
    result = (
        sb.table("books")
        .update(payload)
        .eq("id", book_id)
        .execute()
    )
    return result.data[0]


def save_outline_draft(book_id: str, outline: str, notes_used: str, version: int) -> None:
    """Store a versioned copy of the outline in outline_drafts."""
    sb = get_client()
    sb.table("outline_drafts").insert({
        "book_id": book_id,
        "version": version,
        "outline": outline,
        "notes_used": notes_used,
    }).execute()
    logger.info("Saved outline draft v%d for book_id=%s.", version, book_id)


def log_note(book_id: str, stage: str, note_text: str) -> None:
    """Append a note entry to the notes_log table."""
    if not note_text:
        return
    sb = get_client()
    sb.table("notes_log").insert({
        "book_id": book_id,
        "stage": stage,
        "note_text": note_text,
    }).execute()


# ─── Gating Logic ────────────────────────────────────────────────────────────

def can_generate_outline(book_input: dict[str, Any]) -> tuple[bool, str]:
    """
    Check pre-conditions before generating an outline.

    Returns:
        (True, "") if generation should proceed.
        (False, reason) if the pipeline should pause.
    """
    notes_before = book_input.get("notes_on_outline_before", "").strip()
    if not notes_before:
        return False, "notes_on_outline_before is missing — outline generation requires editor notes."
    return True, ""


def check_outline_review_gate(book_row: dict[str, Any]) -> tuple[bool, str]:
    """
    Evaluate whether the pipeline can proceed past the outline review stage.

    Returns:
        (True, "") → proceed to chapter generation
        (False, reason) → pause
    """
    status = (book_row.get("status_outline_notes") or "").strip().lower()

    if status == NOTES_NO_NOTES_NEEDED:
        return True, ""
    elif status == NOTES_YES:
        return False, (
            f"status_outline_notes='{NOTES_YES}': waiting for post-outline editor notes. "
            "Add notes to 'notes_on_outline_after' and set status to 'no_notes_needed'."
        )
    else:
        return False, (
            f"status_outline_notes='{status}': pipeline paused. "
            "Set to 'no_notes_needed' to proceed or 'yes' to add review notes."
        )


def needs_outline_regeneration(book_row: dict[str, Any]) -> bool:
    """Return True if post-outline notes exist and the outline should be regenerated."""
    return bool((book_row.get("notes_on_outline_after") or "").strip())
