"""
tests/test_chapter.py
Unit tests for chapter gating logic and outline parsing.
"""
import pytest
from stages.chapter_manager import check_chapter_gate
from stages.chapter_generator import parse_outline_chapters


class TestCheckChapterGate:
    def test_no_notes_needed_passes(self):
        ok, _ = check_chapter_gate(1, "no_notes_needed")
        assert ok is True

    def test_yes_with_notes_passes(self):
        ok, _ = check_chapter_gate(1, "yes", "Improve the opening")
        assert ok is True

    def test_yes_without_notes_pauses(self):
        ok, reason = check_chapter_gate(1, "yes", "")
        assert ok is False
        assert "notes" in reason.lower()

    def test_no_pauses(self):
        ok, _ = check_chapter_gate(1, "no")
        assert ok is False

    def test_empty_status_pauses(self):
        ok, _ = check_chapter_gate(1, "")
        assert ok is False


class TestParseOutlineChapters:
    OUTLINE = """
Chapter 1: Introduction to Python
- What is Python?
- Why Python?

Chapter 2: Data Types
- Strings, integers, floats

Chapter 3: Control Flow
- if/else, loops
"""

    def test_parses_all_chapters(self):
        chapters = parse_outline_chapters(self.OUTLINE)
        assert len(chapters) == 3

    def test_chapter_numbers_correct(self):
        chapters = parse_outline_chapters(self.OUTLINE)
        nums = [c["number"] for c in chapters]
        assert nums == [1, 2, 3]

    def test_chapter_titles(self):
        chapters = parse_outline_chapters(self.OUTLINE)
        assert chapters[0]["title"] == "Introduction to Python"
        assert chapters[1]["title"] == "Data Types"

    def test_empty_outline(self):
        chapters = parse_outline_chapters("")
        assert chapters == []

    def test_numbered_list_format(self):
        outline = "1. Intro\n2. Advanced Topics\n3. Conclusion"
        chapters = parse_outline_chapters(outline)
        assert len(chapters) == 3
        assert chapters[0]["title"] == "Intro"
