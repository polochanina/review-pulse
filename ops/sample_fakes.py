"""Add (or remove) made-up fake reviews to demo the dispute assistant.

    python ops/sample_fakes.py            # add 5 sample reviews to the owner's café
    python ops/sample_fakes.py --remove   # delete them again

Uses the same database as the app: local/reviews.db if it exists, else local/demo.db.
"""

from __future__ import annotations

import argparse

from reviewpulse.bootstrap import prepare_data
from reviewpulse.config import get_settings
from reviewpulse.db import init_db
from reviewpulse.samples import add_samples, remove_samples


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", action="store_true", help="delete the sample reviews")
    args = ap.parse_args()

    prepare_data()
    init_db()
    db = get_settings().database_url
    if args.remove:
        print(f"Removed {remove_samples()} sample review(s) from {db}")
        print("Reports generated while they were loaded still include them.")
    else:
        print(f"Added {add_samples()} sample review(s) to {db}")
        print("They count towards ratings, reports and chat answers until you run this again with --remove.")


if __name__ == "__main__":
    main()
