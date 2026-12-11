"""LLM evals (deepeval). They call real models, so they are skipped unless credentials are configured.

Run:  pytest evals -v            (or: deepeval test run evals/)
The agent/report evals run against a deterministic SQLite DB built from synthetic fixtures + GOLD tags,
so their expected answers are known and tagger mistakes don't leak into agent scores.
"""

from __future__ import annotations

import os

import pytest

from evals.judge import ClaudeJudge
from reviewpulse.config import get_settings
from reviewpulse.devtools import seed_fixtures_with_gold_tags, use_database


def _has_llm() -> bool:
    get_settings()  # also loads .env into os.environ
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def pytest_collection_modifyitems(config, items):
    if _has_llm():
        return
    skip = pytest.mark.skip(reason="no LLM credentials (set ANTHROPIC_API_KEY)")
    for item in items:
        item.add_marker(skip)


@pytest.fixture(scope="session")
def eval_db(tmp_path_factory):
    db = tmp_path_factory.mktemp("evaldb") / "eval.db"
    use_database(f"sqlite:///{db.as_posix()}")
    seed_fixtures_with_gold_tags()
    return db


@pytest.fixture(scope="session")
def judge():
    return ClaudeJudge()
