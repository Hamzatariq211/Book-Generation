"""
stages/compiler.py

Compiles all approved chapters into:
  - output/<title>.docx  (Microsoft Word)
  - output/<title>.txt   (Plain text)

Then uploads both files to Supabase Storage (bucket: 'book-outputs')
and updates the book row with the output URL and status 'ready'.

Gating:
  Only compile when final_review_notes_status = 'no_notes_needed'
  OR final review notes exist.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from config.settings import NOTES_NO_NOTES_NEEDED, OUTPUT_DIR
from db.supabase_client import get_client
from stages.chapter_manager import get_all_chapters

logger = logging.getLogger(__name__)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _safe_filename(title: str) -> str:
    return re.sub(r"[^\w\s\-]", "", title).strip().replace(" ", "_")


def _ensure_output_dir() -> Path:
    out = Path(OUTPUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    return out


# ─── Gating Gate ─────────────────────────────────────────────────────────────

def can_compile(book_row: dict[str, Any]) -> tuple[bool, str]:
    """
    Return (True, "") if compilation is allowed, else (False, reason).
    """
    status = (book_row.get("final_review_notes_status") or "").strip().lower()
    notes  = (book_row.get("final_review_notes") or "").strip()

    if status == NOTES_NO_NOTES_NEEDED:
        return True, ""
    if notes:
        return True, ""
    return False, (
        f"final_review_notes_status='{status}': set to 'no_notes_needed' "
        "or provide 'final_review_notes' to trigger compilation."
    )


# ─── Document builders ───────────────────────────────────────────────────────

def _build_docx(
    title: str,
    outline: str,
    chapters: list[dict[str, Any]],
    output_path: Path,
) -> None:
    """Build a styled .docx file."""
    doc = Document()

    # ── Title page ────────────────────────────────────────────────────
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run(title)
    run.bold = True
    run.font.size = Pt(28)
    run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)
    doc.add_paragraph()  # spacer

    # ── Outline ───────────────────────────────────────────────────────
    doc.add_heading("Outline", level=1)
    for line in outline.splitlines():
        if line.strip():
            doc.add_paragraph(line.strip())
    doc.add_page_break()

    # ── Chapters ──────────────────────────────────────────────────────
    for ch in chapters:
        num   = ch["chapter_number"]
        ctitle = ch.get("title") or f"Chapter {num}"
        content = ch.get("content") or ""

        doc.add_heading(f"Chapter {num}: {ctitle}", level=1)
        for para in content.splitlines():
            if para.strip():
                p = doc.add_paragraph(para.strip())
                p.style.font.size = Pt(12)
        doc.add_page_break()

    doc.save(str(output_path))
    logger.info("Saved .docx → %s", output_path)


def _build_txt(
    title: str,
    outline: str,
    chapters: list[dict[str, Any]],
    output_path: Path,
) -> None:
    """Build a plain .txt file."""
    lines: list[str] = [
        title.upper(),
        "=" * len(title),
        "",
        "OUTLINE",
        "-------",
        outline,
        "",
    ]
    for ch in chapters:
        num    = ch["chapter_number"]
        ctitle = ch.get("title") or f"Chapter {num}"
        content = ch.get("content") or ""
        lines += [
            f"\nCHAPTER {num}: {ctitle.upper()}",
            "-" * 40,
            content,
            "",
        ]
    output_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Saved .txt → %s", output_path)


# ─── Supabase Storage upload ─────────────────────────────────────────────────

def _upload_to_storage(book_id: str, file_path: Path) -> str | None:
    """
    Upload a file to Supabase Storage bucket 'book-outputs'.
    Returns the public/signed URL, or None on failure.
    """
    sb = get_client()
    bucket = "book-outputs"
    dest   = f"{book_id}/{file_path.name}"
    try:
        with open(file_path, "rb") as f:
            data = f.read()
        sb.storage.from_(bucket).upload(dest, data, {"upsert": "true"})
        url = sb.storage.from_(bucket).get_public_url(dest)
        logger.info("Uploaded to Supabase Storage: %s", url)
        return url
    except Exception as exc:
        logger.error("Supabase Storage upload failed: %s", exc)
        return None


# ─── Public API ──────────────────────────────────────────────────────────────

def compile_book(book_row: dict[str, Any]) -> dict[str, str]:
    """
    Compile all chapters for a book into .docx and .txt.
    Upload to Supabase Storage and update the book row.

    Args:
        book_row: Full book row dict from Supabase.

    Returns:
        Dict with keys 'docx_path', 'txt_path', and optionally 'storage_url'.
    """
    book_id = book_row["id"]
    title   = book_row["title"]
    outline = book_row.get("outline") or ""

    chapters = get_all_chapters(book_id)
    if not chapters:
        raise ValueError(f"No chapters found for book '{title}' (id={book_id}).")

    out_dir  = _ensure_output_dir()
    filename = _safe_filename(title)
    docx_path = out_dir / f"{filename}.docx"
    txt_path  = out_dir / f"{filename}.txt"

    _build_docx(title, outline, chapters, docx_path)
    _build_txt(title, outline, chapters, txt_path)

    # Upload docx to Supabase Storage
    storage_url = _upload_to_storage(book_id, docx_path)

    # Update book record
    sb = get_client()
    sb.table("books").update({
        "book_output_status": "ready",
        "output_file_url": storage_url,
        "pipeline_state": "done",
    }).eq("id", book_id).execute()
    logger.info("Book '%s' compilation complete.", title)

    return {
        "docx_path": str(docx_path),
        "txt_path": str(txt_path),
        "storage_url": storage_url or "",
    }
