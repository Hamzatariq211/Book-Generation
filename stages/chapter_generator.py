"""
stages/chapter_generator.py

Generates individual book chapters using Google Gemini, with full
context from the book outline and summaries of all previous chapters.
Supports initial generation and note-driven regeneration.
"""
from __future__ import annotations

import logging
import re

import google.genai as genai

from config.settings import GEMINI_API_KEY, GEMINI_MODEL
from stages.llm_client import generate_text

_client = None
logger = logging.getLogger(__name__)


def _get_client():
    global _client
    if _client is None:
        import google.genai as genai
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def parse_outline_chapters(outline: str) -> list[dict[str, str]]:
    """
    Parse an outline string into a list of chapter dicts.

    Returns:
        List of {"number": int, "title": str} dicts.
    """
    chapters: list[dict] = []
    # Match all formats Gemini may produce:
    #  **Chapter 1: Title**       (bold markdown)
    #  ## Chapter 1: Title        (ATX heading)
    #  Chapter 1: Title           (plain text)
    #  1. Title  /  1) Title      (numbered list)
    patterns = [
        r"\*{1,2}chapter\s+(\d+)[:\.\-–—]\s*(.+?)\*{0,2}$",  # **Chapter N: Title**
        r"#{1,3}\s*chapter\s+(\d+)[:\.\-–—]\s*(.+)",           # ## Chapter N: Title
        r"chapter\s+(\d+)[:\.\-–—]\s*(.+)",                    # Chapter N: Title
        r"^(\d+)[.\)]\s+(.+)",                                  # N. Title
    ]
    for line in outline.splitlines():
        clean = line.strip().rstrip("*").strip()
        for pat in patterns:
            m = re.match(pat, clean, re.IGNORECASE)
            if m:
                chapters.append({"number": int(m.group(1)), "title": m.group(2).strip(" *")})
                break
    # Deduplicate by chapter number (keep first occurrence)
    seen: set[int] = set()
    unique: list[dict] = []
    for ch in chapters:
        if ch["number"] not in seen:
            seen.add(ch["number"])
            unique.append(ch)
    return unique


def generate_chapter(
    book_title: str,
    chapter_number: int,
    chapter_title: str,
    outline: str,
    previous_summaries: str,
    chapter_notes: str = "",
    previous_content: str = "",
) -> str:
    """
    Call Gemini to write a single chapter.

    Args:
        book_title:          Title of the book.
        chapter_number:      Chapter index (1-based).
        chapter_title:       Title of this chapter.
        outline:             Full book outline for structural context.
        previous_summaries:  Formatted summaries of earlier chapters.
        chapter_notes:       Editor notes for this chapter (triggers regen if set).
        previous_content:    Prior draft of this chapter (used during regeneration).

    Returns:
        The generated chapter text.
    """
    context_block = ""
    if previous_summaries:
        context_block = f"\n{previous_summaries}\n"

    if chapter_notes and previous_content:
        # ── Regeneration mode ──────────────────────────────────────────
        prompt = f"""You are an expert book author.

Book Title: "{book_title}"

Full Outline:
{outline}
{context_block}
You previously wrote Chapter {chapter_number}: "{chapter_title}".
Here is the previous draft:
---
{previous_content}
---

The editor has provided the following revision notes:
{chapter_notes}

Please rewrite Chapter {chapter_number} incorporating the editor's feedback.
Maintain narrative continuity with previous chapters.
Write in a professional, engaging style appropriate to the book's subject.
Return only the chapter content starting with the chapter heading."""
        logger.info("Regenerating Chapter %d for '%s'.", chapter_number, book_title)
    else:
        # ── Initial generation mode ────────────────────────────────────
        extra_notes = f"\nEditor notes for this chapter:\n{chapter_notes}\n" if chapter_notes else ""
        prompt = f"""You are an expert book author.

Book Title: "{book_title}"

Full Outline:
{outline}
{context_block}
Now write Chapter {chapter_number}: "{chapter_title}".
{extra_notes}
Guidelines:
- Use the outline as your structural guide.
- Maintain narrative and thematic continuity with previous chapters.
- Write in an engaging, professional style suited to the subject.
- Aim for 800-1500 words.
- Begin with the chapter heading (e.g., "Chapter {chapter_number}: {chapter_title}").
- Return only the chapter content, nothing else."""
        logger.info("Generating Chapter %d for '%s'.", chapter_number, book_title)

    try:
        content = generate_text(prompt).strip()
        logger.info("Chapter %d generated (%d chars).", chapter_number, len(content))
        return content
    except Exception as exc:
        logger.error("LLM chapter generation failed for Chapter %d: %s", chapter_number, exc)
        raise
