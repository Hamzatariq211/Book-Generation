"""
stages/input_reader.py

Reads the input Excel file (input.xlsx) and returns a list of book dicts.

Expected columns in the Excel sheet (row 1 = headers):
  - title                    (required)
  - notes_on_outline_before  (required before generating outline)
  - notes_on_outline_after   (optional, post-outline editor notes)
  - status_outline_notes     (yes | no | no_notes_needed)
  - final_review_notes       (optional)
  - final_review_notes_status (yes | no | no_notes_needed)

Chapter-level columns (optional, for pre-loading chapter notes):
  - chapter_notes_<N>        (notes for chapter N, e.g. chapter_notes_1)
  - chapter_notes_status_<N> (yes | no | no_notes_needed for chapter N)
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import openpyxl

logger = logging.getLogger(__name__)


def read_input(filepath: str | Path) -> list[dict[str, Any]]:
    """
    Parse the input Excel file and return a list of book configuration dicts.
    Each dict maps column names to cell values.

    Args:
        filepath: Path to the .xlsx input file.

    Returns:
        List of book dicts with normalised keys.

    Raises:
        FileNotFoundError: If the Excel file doesn't exist.
        ValueError: If the 'title' column is missing.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path.resolve()}")

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active

    # Build header → column-index map (1-based)
    headers: list[str] = []
    for cell in ws[1]:
        headers.append(str(cell.value).strip().lower() if cell.value else "")

    if "title" not in headers:
        raise ValueError("Input file must have a 'title' column.")

    books: list[dict[str, Any]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        # Skip fully empty rows
        if all(v is None for v in row):
            continue

        entry: dict[str, Any] = {}
        for idx, header in enumerate(headers):
            raw = row[idx]
            entry[header] = str(raw).strip() if raw is not None else ""

        # Normalise empty strings to empty string (not None)
        title = entry.get("title", "")
        if not title:
            logger.warning("Skipping row with empty title.")
            continue

        books.append(entry)
        logger.info("Loaded book input: '%s'", title)

    logger.info("Total books loaded from input file: %d", len(books))
    return books


def get_chapter_notes(book: dict[str, Any]) -> dict[int, dict[str, str]]:
    """
    Extract per-chapter notes from a book input dict.

    Returns a dict mapping chapter_number → {notes, status}.
    Example keys: 'chapter_notes_1', 'chapter_notes_status_1'
    """
    chapter_data: dict[int, dict[str, str]] = {}
    for key, value in book.items():
        if key.startswith("chapter_notes_status_"):
            try:
                num = int(key.split("_")[-1])
            except ValueError:
                continue
            chapter_data.setdefault(num, {})["status"] = value or "no"
        elif key.startswith("chapter_notes_") and not key.startswith("chapter_notes_status_"):
            try:
                num = int(key.split("_")[-1])
            except ValueError:
                continue
            chapter_data.setdefault(num, {})["notes"] = value or ""
    return chapter_data
