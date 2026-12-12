"""Seed a database: ingest from file and tag synchronously.

Used for evals/CI and for quick local runs:
    DATABASE_URL=sqlite:///evals/eval.db AS_OF=2026-12-01 python ops/seed.py --fixtures-only
"""

from __future__ import annotations

import argparse
from pathlib import Path

from reviewpulse.config import get_settings
from reviewpulse.db import init_db
from reviewpulse.services.ingestion.pipeline import ingest
from reviewpulse.services.ingestion.sources import FileSource
from reviewpulse.services.tagging import tag_pending


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures-only", action="store_true", help="ignore data/raw, use synthetic fixtures")
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--no-tag", action="store_true")
    args = ap.parse_args()

    init_db()
    raw_dir = Path("/nonexistent") if args.fixtures_only else get_settings().data_dir / "raw"
    results = ingest(source=FileSource(raw_dir=raw_dir), limit=args.limit)
    for r in results:
        print(f"{r.location_key}: fetched={r.fetched} new={r.new}")
    if not args.no_tag:
        print(f"tagged {tag_pending()} reviews")


if __name__ == "__main__":
    main()
