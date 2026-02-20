"""
tests/test_input_reader.py
Unit tests for the Excel input reader.
"""
import pytest
from pathlib import Path
import openpyxl
from stages.input_reader import read_input, get_chapter_notes


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_xlsx(tmp_path: Path) -> Path:
    """Create a minimal test input.xlsx in a temp directory."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([
        "title",
        "notes_on_outline_before",
        "notes_on_outline_after",
        "status_outline_notes",
        "final_review_notes",
        "final_review_notes_status",
        "chapter_notes_1",
        "chapter_notes_status_1",
        "chapter_notes_2",
        "chapter_notes_status_2",
    ])
    ws.append([
        "The Art of Python",
        "Focus on beginner-friendly examples",
        "Add more real-world projects",
        "no_notes_needed",
        "",
        "no",
        "Emphasize simplicity",
        "yes",
        "",
        "no_notes_needed",
    ])
    ws.append([None] * 10)  # empty row — should be skipped
    path = tmp_path / "input.xlsx"
    wb.save(path)
    return path


# ─── Tests ───────────────────────────────────────────────────────────────────

def test_read_input_returns_books(sample_xlsx):
    books = read_input(sample_xlsx)
    assert len(books) == 1
    assert books[0]["title"] == "The Art of Python"


def test_read_input_notes_before(sample_xlsx):
    books = read_input(sample_xlsx)
    assert "beginner-friendly" in books[0]["notes_on_outline_before"]


def test_read_input_status_outline(sample_xlsx):
    books = read_input(sample_xlsx)
    assert books[0]["status_outline_notes"] == "no_notes_needed"


def test_read_input_missing_file():
    with pytest.raises(FileNotFoundError):
        read_input("/non/existent/path.xlsx")


def test_read_input_missing_title_column(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["notes_on_outline_before"])
    ws.append(["some notes"])
    path = tmp_path / "bad.xlsx"
    wb.save(path)
    with pytest.raises(ValueError, match="title"):
        read_input(path)


def test_get_chapter_notes(sample_xlsx):
    books = read_input(sample_xlsx)
    ch_notes = get_chapter_notes(books[0])
    assert ch_notes[1]["notes"] == "Emphasize simplicity"
    assert ch_notes[1]["status"] == "yes"
    assert ch_notes[2]["status"] == "no_notes_needed"
