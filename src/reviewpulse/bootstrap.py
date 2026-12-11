"""Pick the database before the app starts. Startup never fetches or tags anything.

If local/reviews.db exists (real reviews, loaded once by hand) the app uses it:

    python ops/fetch_reviews.py --limit 100
    DATABASE_URL=sqlite:///local/reviews.db python ops/seed.py

Otherwise it falls back to the synthetic sample data in local/demo.db.
"""

from __future__ import annotations

import os
from pathlib import Path

from reviewpulse.config import ROOT, get_settings
from reviewpulse.devtools import FIXTURES_AS_OF, seed_fixtures_with_gold_tags, use_database

REAL_DB = ROOT / "local" / "reviews.db"


def prepare_data() -> None:
    if REAL_DB.exists():
        use_database(f"sqlite:///{REAL_DB.as_posix()}", as_of=None)  # real data: real clock
    else:
        _load_sample_reviews()


def _load_sample_reviews() -> None:
    os.environ.setdefault("AS_OF", FIXTURES_AS_OF)  # the sample reviews are dated relative to this day
    get_settings.cache_clear()
    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        db_path = Path(url.removeprefix("sqlite:///"))
        if not db_path.exists():
            db_path.parent.mkdir(parents=True, exist_ok=True)
            seed_fixtures_with_gold_tags()
