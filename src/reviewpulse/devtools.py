"""Dev/eval helpers: build a deterministic database from synthetic fixtures + GOLD tags (no LLM).

Using gold tags lets us evaluate the agent and reports in isolation from tagging errors (component-level evals).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from reviewpulse.config import ROOT

GOLDEN = ROOT / "evals" / "data" / "tagging_golden_synthetic.jsonl"
FIXTURES_AS_OF = "2026-12-01T12:00:00"


def load_golden(path: Path = GOLDEN) -> list[dict]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


def use_database(url: str, as_of: str | None = FIXTURES_AS_OF) -> None:
    """Point the app at another DB (and frozen clock) in-process, resetting cached settings/engines."""
    from reviewpulse.config import get_settings
    from reviewpulse.db import get_engine

    os.environ["DATABASE_URL"] = url
    if as_of:
        os.environ["AS_OF"] = as_of
    get_settings.cache_clear()
    get_engine.cache_clear()


def seed_fixtures_with_gold_tags() -> None:
    from reviewpulse.db import Base, Review, ReviewAspect, ReviewTagRow, get_engine, init_db, session_scope
    from reviewpulse.services.ingestion.pipeline import ingest
    from reviewpulse.services.ingestion.sources import FileSource

    Base.metadata.drop_all(get_engine())
    init_db()
    ingest(source=FileSource(raw_dir=Path("/nonexistent")))
    with session_scope() as s:
        for g in load_golden():
            lab = g["gold"]
            s.add(
                ReviewTagRow(
                    review_id=g["review_id"],
                    language="xx",
                    overall_sentiment=lab["overall_sentiment"],
                    summary_en="(gold label)",
                    needs_reply=lab["needs_reply"],
                    urgency=lab["urgency"],
                    suspicious=lab["suspicious"],
                    model="gold",
                    raw=lab,
                )
            )
            for aspect, sent in lab["aspects"].items():
                s.add(ReviewAspect(review_id=g["review_id"], aspect=aspect, sentiment=sent, evidence="-"))
            s.get(Review, g["review_id"]).tag_status = "done"
