"""Unit-test fixtures: an isolated SQLite DB seeded from synthetic fixtures + gold tags (no LLM)."""

from __future__ import annotations

import pytest

from reviewpulse.devtools import seed_fixtures_with_gold_tags, use_database


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "test.db"
    use_database(f"sqlite:///{db.as_posix()}")
    seed_fixtures_with_gold_tags()
    yield db
