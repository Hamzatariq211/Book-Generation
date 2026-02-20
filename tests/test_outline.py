"""
tests/test_outline.py
Unit tests for outline gating logic (no real LLM/DB calls).
"""
import pytest
from stages.outline_manager import can_generate_outline, check_outline_review_gate, needs_outline_regeneration


class TestCanGenerateOutline:
    def test_passes_with_notes(self):
        ok, reason = can_generate_outline({"notes_on_outline_before": "Write about AI"})
        assert ok is True
        assert reason == ""

    def test_fails_without_notes(self):
        ok, reason = can_generate_outline({"notes_on_outline_before": ""})
        assert ok is False
        assert "missing" in reason.lower()

    def test_fails_with_missing_key(self):
        ok, reason = can_generate_outline({})
        assert ok is False


class TestCheckOutlineReviewGate:
    def test_no_notes_needed_passes(self):
        ok, _ = check_outline_review_gate({"status_outline_notes": "no_notes_needed"})
        assert ok is True

    def test_yes_pauses(self):
        ok, reason = check_outline_review_gate({"status_outline_notes": "yes"})
        assert ok is False
        assert "waiting" in reason.lower()

    def test_no_pauses(self):
        ok, reason = check_outline_review_gate({"status_outline_notes": "no"})
        assert ok is False

    def test_empty_pauses(self):
        ok, _ = check_outline_review_gate({"status_outline_notes": ""})
        assert ok is False


class TestNeedsRegeneration:
    def test_regen_when_notes_after_exist(self):
        assert needs_outline_regeneration({"notes_on_outline_after": "Add more chapters"}) is True

    def test_no_regen_when_empty(self):
        assert needs_outline_regeneration({"notes_on_outline_after": ""}) is False

    def test_no_regen_when_missing_key(self):
        assert needs_outline_regeneration({}) is False
