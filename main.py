"""
main.py — CLI entry point for the Book Generation System.

Usage:
    python main.py --run          Run the full pipeline
    python main.py --dry-run      Parse input and show DB state, no LLM calls
    python main.py --status       Print current state of all books in DB
"""
from __future__ import annotations

import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def print_status() -> None:
    """Print a quick status table of all books in Supabase."""
    from db.supabase_client import get_client
    sb = get_client()
    books = sb.table("books").select("title, pipeline_state, book_output_status, updated_at").execute()
    if not books.data:
        print("No books found in database.")
        return

    print(f"\n{'Title':<40} {'State':<25} {'Output':<15} {'Updated'}")
    print("-" * 100)
    for b in books.data:
        print(
            f"{b['title'][:38]:<40} "
            f"{(b['pipeline_state'] or ''):<25} "
            f"{(b['book_output_status'] or ''):<15} "
            f"{b['updated_at'][:19]}"
        )
    print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated Book Generation System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --run         Run the pipeline
  python main.py --dry-run     Validate input without calling LLM
  python main.py --status      Show all books and their pipeline state
        """,
    )
    parser.add_argument("--run",     action="store_true", help="Execute the full pipeline")
    parser.add_argument("--dry-run", action="store_true", help="Run without LLM calls")
    parser.add_argument("--status",  action="store_true", help="Show book status table")
    args = parser.parse_args()

    if args.status:
        print_status()
        return

    if args.dry_run or args.run:
        from orchestrator import run_pipeline
        run_pipeline(dry_run=args.dry_run)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
