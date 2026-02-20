"""
api/server.py

Flask REST API server that exposes the book generation pipeline
to the web frontend dashboard.

Endpoints:
  GET  /api/books                      - list all books + pipeline state
  POST /api/books                      - add a new book (from JSON body)
  GET  /api/books/<id>                 - get one book with its chapters
  POST /api/books/<id>/run             - trigger pipeline for this book
  PUT  /api/books/<id>                 - update fields (notes, status flags)
  GET  /api/books/<id>/chapters        - get all chapters for a book
  POST /api/books/<id>/chapters/<n>/run - regenerate a specific chapter
  GET  /api/health                     - health check

Run with:
    .venv/bin/python api/server.py
"""
from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, jsonify, request
from flask_cors import CORS

from db.supabase_client import get_client
from stages.outline_manager import upsert_book, update_book
from orchestrator import run_book

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# ─── Helpers ─────────────────────────────────────────────────────────────────

def _ok(data, status=200):
    return jsonify({"success": True, "data": data}), status


def _err(message, status=400):
    return jsonify({"success": False, "error": message}), status


def _run_pipeline_async(book_input: dict):
    """Run the pipeline in a background thread so the HTTP request returns fast."""
    try:
        run_book(book_input)
    except Exception as exc:
        logger.error("Pipeline error: %s", exc, exc_info=True)


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return _ok({"status": "ok"})


@app.get("/api/books")
def list_books():
    sb = get_client()
    result = (
        sb.table("books")
        .select("id, title, pipeline_state, book_output_status, output_file_url, created_at, updated_at")
        .order("created_at", desc=True)
        .execute()
    )
    return _ok(result.data or [])


@app.post("/api/books")
def create_book():
    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()
    if not title:
        return _err("'title' is required.")

    book_input = {
        "title": title,
        "notes_on_outline_before": body.get("notes_on_outline_before", ""),
        "notes_on_outline_after": body.get("notes_on_outline_after", ""),
        "status_outline_notes": body.get("status_outline_notes", "no"),
        "final_review_notes": body.get("final_review_notes", ""),
        "final_review_notes_status": body.get("final_review_notes_status", "no"),
    }
    row = upsert_book(book_input)
    return _ok(row, 201)


@app.get("/api/books/<book_id>")
def get_book(book_id: str):
    sb = get_client()
    result = sb.table("books").select("*").eq("id", book_id).maybe_single().execute()
    if not result.data:
        return _err("Book not found.", 404)
    return _ok(result.data)


@app.put("/api/books/<book_id>")
def update_book_route(book_id: str):
    body = request.get_json(silent=True) or {}
    allowed = {
        "notes_on_outline_before", "notes_on_outline_after",
        "status_outline_notes", "final_review_notes",
        "final_review_notes_status",
    }
    payload = {k: v for k, v in body.items() if k in allowed}
    if not payload:
        return _err("No valid fields to update.")
    updated = update_book(book_id, payload)
    return _ok(updated)


@app.post("/api/books/<book_id>/run")
def run_book_route(book_id: str):
    sb = get_client()
    result = sb.table("books").select("*").eq("id", book_id).maybe_single().execute()
    if not result.data:
        return _err("Book not found.", 404)

    row = result.data
    book_input = {
        "title": row["title"],
        "notes_on_outline_before": row.get("notes_on_outline_before") or "",
        "notes_on_outline_after": row.get("notes_on_outline_after") or "",
        "status_outline_notes": row.get("status_outline_notes") or "no",
        "final_review_notes": row.get("final_review_notes") or "",
        "final_review_notes_status": row.get("final_review_notes_status") or "no",
    }

    t = threading.Thread(target=_run_pipeline_async, args=(book_input,), daemon=True)
    t.start()

    return _ok({"message": f"Pipeline started for '{row['title']}'"})


@app.get("/api/books/<book_id>/chapters")
def get_chapters(book_id: str):
    sb = get_client()
    result = (
        sb.table("chapters")
        .select("*")
        .eq("book_id", book_id)
        .order("chapter_number")
        .execute()
    )
    return _ok(result.data or [])


@app.post("/api/books/<book_id>/chapters/<int:chapter_num>/run")
def regenerate_chapter(book_id: str, chapter_num: int):
    """Mark a chapter for regeneration by updating its notes_status, then re-run."""
    body = request.get_json(silent=True) or {}
    notes = body.get("chapter_notes", "")
    sb = get_client()
    sb.table("chapters").update({
        "chapter_notes": notes,
        "chapter_notes_status": "yes",
    }).match({"book_id": book_id, "chapter_number": chapter_num}).execute()

    # Also fetch full book to build book_input for pipeline
    book_result = sb.table("books").select("*").eq("id", book_id).maybe_single().execute()
    if not book_result.data:
        return _err("Book not found.", 404)
    row = book_result.data
    book_input = {
        "title": row["title"],
        "notes_on_outline_before": row.get("notes_on_outline_before") or "",
        "notes_on_outline_after": row.get("notes_on_outline_after") or "",
        "status_outline_notes": "no_notes_needed",
        "final_review_notes": row.get("final_review_notes") or "",
        "final_review_notes_status": row.get("final_review_notes_status") or "no",
        f"chapter_notes_{chapter_num}": notes,
        f"chapter_notes_status_{chapter_num}": "yes",
    }
    t = threading.Thread(target=_run_pipeline_async, args=(book_input,), daemon=True)
    t.start()
    return _ok({"message": f"Regenerating chapter {chapter_num}..."})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
