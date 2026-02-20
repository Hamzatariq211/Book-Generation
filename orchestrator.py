"""
orchestrator.py

Main pipeline runner for the Automated Book Generation System.
Implements a state machine that drives each book through all stages:

  PENDING → OUTLINE_PENDING → OUTLINE_REVIEW → CHAPTERS_IN_PROGRESS → COMPILATION → DONE

Re-running the orchestrator resumes from where each book left off
(state is persisted in the Supabase `books.pipeline_state` column).
"""
from __future__ import annotations

import logging
import sys
from typing import Any

from config.settings import (
    INPUT_FILE,
    NOTES_NO_NOTES_NEEDED,
    NOTES_YES,
    STATE_CHAPTERS_IN_PROGRESS,
    STATE_COMPILATION,
    STATE_DONE,
    STATE_OUTLINE_PENDING,
    STATE_OUTLINE_REVIEW,
    STATE_PAUSED,
    STATE_PENDING,
)
from notifications.notifier import notify
from stages.chapter_generator import generate_chapter, parse_outline_chapters
from stages.chapter_manager import (
    check_chapter_gate,
    get_all_chapters,
    get_chapter,
    get_chapter_notes_from_input,
    upsert_chapter,
)
from stages.chapter_summary import get_all_summaries, summarise_chapter
from stages.compiler import can_compile, compile_book
from stages.input_reader import get_chapter_notes, read_input
from stages.outline_generator import generate_outline
from stages.outline_manager import (
    can_generate_outline,
    check_outline_review_gate,
    get_book_by_title,
    log_note,
    needs_outline_regeneration,
    save_outline_draft,
    update_book,
    upsert_book,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


# ─── Stage handlers ──────────────────────────────────────────────────────────

def _stage_outline(book_input: dict[str, Any], book_row: dict[str, Any]) -> dict[str, Any]:
    """
    Handle outline generation and optional regeneration.
    Returns the updated book_row.
    """
    title         = book_row["title"]
    book_id       = book_row["id"]
    notes_before  = book_input.get("notes_on_outline_before", "").strip()
    notes_after   = book_input.get("notes_on_outline_after", "").strip()
    prev_outline  = book_row.get("outline") or ""

    # Determine draft version
    version = 1 if not prev_outline else 2

    if needs_outline_regeneration(book_row) and prev_outline:
        # ── Regeneration ──────────────────────────────────────────────
        outline = generate_outline(title, notes_before, notes_after, prev_outline)
        log_note(book_id, "outline_after", notes_after)
        notify(
            "Outline Regenerated",
            f"The outline for '{title}' has been updated based on your notes.\n\n{outline[:500]}...",
        )
    else:
        # ── Initial generation ────────────────────────────────────────
        outline = generate_outline(title, notes_before)
        log_note(book_id, "outline_before", notes_before)
        notify(
            "Outline Ready for Review",
            (
                f"The outline for '{title}' has been generated and is pending editor review.\n\n"
                f"{outline[:500]}...\n\n"
                "Update 'status_outline_notes' in input.xlsx to proceed."
            ),
        )

    save_outline_draft(book_id, outline, notes_before + "\n" + notes_after, version)

    book_row = update_book(book_id, {
        "outline": outline,
        "notes_on_outline_before": notes_before,
        "notes_on_outline_after": notes_after,
        "pipeline_state": STATE_OUTLINE_REVIEW,
        "status_outline_notes": book_input.get("status_outline_notes", "no"),
    })
    logger.info("Outline saved for '%s'.", title)
    return book_row


def _stage_chapters(
    book_input: dict[str, Any],
    book_row: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """
    Generate all chapters (sequentially) with context chaining.
    Pauses if any chapter's gate is not met.

    Returns:
        (updated_book_row, all_chapters_done: bool)
    """
    title    = book_row["title"]
    book_id  = book_row["id"]
    outline  = book_row.get("outline") or ""

    parsed_chapters = parse_outline_chapters(outline)
    if not parsed_chapters:
        logger.error("Could not parse chapters from outline for '%s'.", title)
        return book_row, False

    chapter_notes_map = get_chapter_notes(book_input)
    all_done = True

    for ch in parsed_chapters:
        num      = ch["number"]
        ch_title = ch["title"]

        # Fetch notes/status from input
        notes, notes_status = get_chapter_notes_from_input(num, chapter_notes_map)

        # Check gate
        can_go, reason = check_chapter_gate(num, notes_status, notes)
        if not can_go:
            logger.warning("Chapter %d paused: %s", num, reason)
            notify(
                f"Waiting for Chapter {num} Notes",
                f"Book: '{title}'\nChapter {num}: {ch_title}\n{reason}",
            )
            all_done = False
            continue  # try next chapter (non-blocking for others)

        # Check if already generated (skip if content exists and not regen)
        existing = get_chapter(book_id, num)
        if existing and existing.get("content") and notes_status != NOTES_YES:
            logger.info("Chapter %d already generated — skipping.", num)
            # Ensure summary exists
            if not existing.get("summary"):
                summarise_chapter(book_id, num, existing["content"])
            continue

        # Build context from prior summaries
        previous_summaries = get_all_summaries(book_id, up_to_chapter=num)

        # Generate chapter
        prev_content = (existing or {}).get("content", "")
        content = generate_chapter(
            book_title=title,
            chapter_number=num,
            chapter_title=ch_title,
            outline=outline,
            previous_summaries=previous_summaries,
            chapter_notes=notes,
            previous_content=prev_content if notes else "",
        )

        # Persist chapter
        upsert_chapter(
            book_id=book_id,
            chapter_number=num,
            chapter_title=ch_title,
            content=content,
            chapter_notes=notes,
            chapter_notes_status=notes_status,
        )

        # Generate and save summary
        summarise_chapter(book_id, num, content)
        log_note(book_id, f"chapter_{num}", notes)

    return book_row, all_done


def _stage_compilation(book_row: dict[str, Any]) -> None:
    """Compile chapters into output files and notify."""
    title = book_row["title"]

    can_go, reason = can_compile(book_row)
    if not can_go:
        logger.warning("Compilation paused for '%s': %s", title, reason)
        notify("Final Review Pending", f"Book: '{title}'\n{reason}")
        update_book(book_row["id"], {"pipeline_state": STATE_PAUSED})
        return

    outputs = compile_book(book_row)
    notify(
        "Final Draft Compiled! 🎉",
        (
            f"The book '{title}' has been compiled successfully.\n"
            f"  .docx: {outputs['docx_path']}\n"
            f"  .txt:  {outputs['txt_path']}\n"
            f"  Supabase URL: {outputs.get('storage_url', 'N/A')}"
        ),
    )
    logger.info("Compilation complete for '%s'.", title)


# ─── Per-book pipeline ───────────────────────────────────────────────────────

def run_book(book_input: dict[str, Any], dry_run: bool = False) -> None:
    """Run all pipeline stages for a single book."""
    title = book_input.get("title", "").strip()
    logger.info("=" * 60)
    logger.info("Processing book: '%s'", title)

    # ── Upsert book into DB ──────────────────────────────────────────
    book_row = upsert_book({
        "title": title,
        "notes_on_outline_before": book_input.get("notes_on_outline_before", ""),
        "notes_on_outline_after": book_input.get("notes_on_outline_after", ""),
        "status_outline_notes": book_input.get("status_outline_notes", "no"),
        "final_review_notes": book_input.get("final_review_notes", ""),
        "final_review_notes_status": book_input.get("final_review_notes_status", "no"),
    })

    state = book_row.get("pipeline_state") or STATE_PENDING

    if dry_run:
        logger.info("[DRY RUN] Book '%s' state: %s — no LLM calls made.", title, state)
        return

    # ── STATE: PENDING / OUTLINE_PENDING ────────────────────────────
    if state in (STATE_PENDING, STATE_OUTLINE_PENDING):
        ok, reason = can_generate_outline(book_input)
        if not ok:
            logger.warning("Outline generation skipped for '%s': %s", title, reason)
            notify("Outline Generation Paused", f"Book: '{title}'\n{reason}")
            update_book(book_row["id"], {"pipeline_state": STATE_PAUSED})
            return

        book_row = update_book(book_row["id"], {"pipeline_state": STATE_OUTLINE_PENDING})
        book_row = _stage_outline(book_input, book_row)
        state    = book_row.get("pipeline_state") or STATE_OUTLINE_REVIEW

    # ── STATE: OUTLINE_REVIEW ────────────────────────────────────────
    if state == STATE_OUTLINE_REVIEW:
        # Refresh from DB to pick up any status changes
        book_row = get_book_by_title(title) or book_row
        # Sync status_outline_notes from input (editor may have updated the file)
        fresh_status = book_input.get("status_outline_notes", "").strip()
        if fresh_status:
            book_row = update_book(book_row["id"], {"status_outline_notes": fresh_status})

        # Check for regen need
        if needs_outline_regeneration(book_row):
            book_row = _stage_outline(book_input, book_row)

        can_go, reason = check_outline_review_gate(book_row)
        if not can_go:
            logger.warning("Outline review gate not met for '%s': %s", title, reason)
            update_book(book_row["id"], {"pipeline_state": STATE_PAUSED})
            return

        book_row = update_book(book_row["id"], {"pipeline_state": STATE_CHAPTERS_IN_PROGRESS})
        state    = STATE_CHAPTERS_IN_PROGRESS

    # ── STATE: CHAPTERS_IN_PROGRESS ──────────────────────────────────
    if state == STATE_CHAPTERS_IN_PROGRESS:
        book_row, all_done = _stage_chapters(book_input, book_row)

        if not all_done:
            logger.info("Chapter generation incomplete for '%s' — re-run to continue.", title)
            update_book(book_row["id"], {"pipeline_state": STATE_CHAPTERS_IN_PROGRESS})
            return

        book_row = update_book(book_row["id"], {
            "pipeline_state": STATE_COMPILATION,
            "final_review_notes": book_input.get("final_review_notes", ""),
            "final_review_notes_status": book_input.get("final_review_notes_status", "no"),
        })
        state = STATE_COMPILATION

    # ── STATE: COMPILATION ───────────────────────────────────────────
    if state == STATE_COMPILATION:
        book_row = get_book_by_title(title) or book_row
        _stage_compilation(book_row)

    if state == STATE_DONE:
        logger.info("Book '%s' is already complete.", title)


# ─── Main entry point ────────────────────────────────────────────────────────

def run_pipeline(dry_run: bool = False) -> None:
    """Read all books from the input file and process each."""
    books = read_input(INPUT_FILE)
    if not books:
        logger.warning("No books found in input file '%s'.", INPUT_FILE)
        return

    logger.info("Starting pipeline for %d book(s).", len(books))
    for book_input in books:
        try:
            run_book(book_input, dry_run=dry_run)
        except Exception as exc:
            title = book_input.get("title", "Unknown")
            logger.error("Pipeline error for '%s': %s", title, exc, exc_info=True)
            notify(
                "Pipeline Error",
                f"An error occurred while processing '{title}':\n{exc}",
            )
