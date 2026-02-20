"""
stages/chapter_summary.py

Generates a concise summary of a chapter and stores it in Supabase.
The summary is used as context when generating subsequent chapters.
"""
from __future__ import annotations

import logging

from config.settings import GEMINI_MODEL
from db.supabase_client import get_client
from stages.llm_client import generate_text

logger = logging.getLogger(__name__)

def summarise_chapter(book_id: str, chapter_number: int, content: str) -> str:
    """
    Summarise a chapter using Gemini and persist the summary to Supabase.

    Args:
        book_id:        UUID of the parent book.
        chapter_number: Chapter index (1-based).
        content:        Full chapter text.

    Returns:
        The generated summary string.
    """
    prompt = (
        f"Summarise the following chapter (Chapter {chapter_number}) in 3-5 concise sentences "
        "that capture the main points, key arguments, and narrative developments. "
        "This summary will be used as context when writing the next chapter.\n\n"
        f"{content}"
    )

    try:
        summary = generate_text(prompt).strip()
    except Exception as exc:
        logger.error("Failed to summarise chapter %d: %s", chapter_number, exc)
        raise

    # Persist to Supabase
    sb = get_client()
    sb.table("chapters").update({"summary": summary}).match(
        {"book_id": book_id, "chapter_number": chapter_number}
    ).execute()
    logger.info("Saved summary for Chapter %d (book_id=%s).", chapter_number, book_id)

    return summary


def get_all_summaries(book_id: str, up_to_chapter: int) -> str:
    """
    Retrieve summaries for chapters 1 through (up_to_chapter - 1) from Supabase.
    Returns a formatted string ready to be injected into a prompt.

    Args:
        book_id:        UUID of the book.
        up_to_chapter:  Generate context for chapters BEFORE this number.

    Returns:
        A formatted multi-line string of chapter summaries, or an empty string
        if this is the first chapter.
    """
    if up_to_chapter <= 1:
        return ""

    sb = get_client()
    result = (
        sb.table("chapters")
        .select("chapter_number, title, summary")
        .eq("book_id", book_id)
        .lt("chapter_number", up_to_chapter)
        .order("chapter_number")
        .execute()
    )

    if not result.data:
        return ""

    lines: list[str] = ["=== Previous Chapter Summaries ==="]
    for ch in result.data:
        num = ch["chapter_number"]
        title = ch.get("title") or f"Chapter {num}"
        summary = ch.get("summary") or "(summary not yet generated)"
        lines.append(f"\nChapter {num}: {title}\n{summary}")

    return "\n".join(lines)
