"""Purge notes that have been in the trash for more than N days (default 30).

Run from the project root:
    uv run python -m scripts.purge_trash            # default: 30 days
    uv run python -m scripts.purge_trash --days 7

Intended to be run once a day by a scheduler such as cron.
"""
import argparse
from datetime import timedelta

from app.database import SessionLocal
from app.services.note_service import TRASH_RETENTION, purge_expired_trash


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Permanently delete notes left in the trash too long.")
    parser.add_argument(
        "--days",
        type=int,
        default=TRASH_RETENTION.days,
        help=f"purge notes deleted more than this many days ago (default {TRASH_RETENTION.days})",
    )
    args = parser.parse_args(argv)
    if args.days < 0:
        parser.error("--days must be 0 or more")

    with SessionLocal() as db:
        removed = purge_expired_trash(db, older_than=timedelta(days=args.days))

    print(f"Purged {removed} note(s) deleted more than {args.days} day(s) ago.")
    return removed


if __name__ == "__main__":
    main()