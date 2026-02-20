"""
stages/outline_generator.py

Generates a book outline (and regenerates it with post-outline notes)
using Google Gemini.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

from config.settings import GEMINI_MODEL  # still used as default label
from stages.llm_client import generate_text


def generate_outline(
    title: str,
    notes_before: str,
    notes_after: str = "",
    previous_outline: str = "",
) -> str:
    """
    Call Gemini to produce a chapter-by-chapter book outline.

    Args:
        title:            The book title.
        notes_before:     Editor notes submitted BEFORE outline generation.
        notes_after:      Editor notes submitted AFTER seeing the first outline
                          (triggers regeneration when non-empty).
        previous_outline: The existing outline text (used during regeneration).

    Returns:
        The generated (or regenerated) outline as a plain-text string.
    """
    model = GEMINI_MODEL  # placeholder — actual call uses lazy client below

    if notes_after and previous_outline:
        # ── Regeneration mode ──────────────────────────────────────────
        prompt = f"""You are an expert book editor.

A book outline was previously generated for the title: "{title}"

Original editor notes: {notes_before}

Previously generated outline:
{previous_outline}

The editor has now provided additional feedback:
{notes_after}

Please revise the outline based on the editor's feedback. Keep the structure
clear with numbered chapters and brief descriptions of what each chapter covers.
Return only the revised outline, nothing else."""
        logger.info("Regenerating outline for '%s' with post-outline notes.", title)
    else:
        # ── Initial generation mode ────────────────────────────────────
        prompt = f"""You are an expert book author and editor.

Create a detailed, chapter-by-chapter outline for a book with the following title:
"{title}"

Editor's notes and requirements:
{notes_before}

Format the outline as follows:
- List each chapter with its number and title
- Under each chapter, provide 3-5 bullet points describing the key topics covered
- Aim for 8-12 chapters appropriate to the subject matter
- Make the outline comprehensive enough to guide a full-length book

Return only the outline, nothing else."""
        logger.info("Generating initial outline for '%s'.", title)

    try:
        outline = generate_text(prompt).strip()
        logger.info("Outline generated successfully (%d chars).", len(outline))
        return outline
    except Exception as exc:
        logger.error("LLM outline generation failed: %s", exc)
        raise
