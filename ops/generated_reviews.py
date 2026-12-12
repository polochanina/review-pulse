"""Load (or remove) the generated fake reviews that demo the dispute assistant.

    python ops/generated_reviews.py            # 5 per café
    python ops/generated_reviews.py --remove   # delete them again

Uses the same database as the app: local/reviews.db if it exists, else local/demo.db.
"""

from __future__ import annotations

import argparse

from reviewpulse.bootstrap import prepare_data
from reviewpulse.config import get_settings
from reviewpulse.db import init_db
from reviewpulse.generated import add_generated, remove_generated


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", action="store_true", help="delete the generated reviews")
    args = ap.parse_args()

    prepare_data()
    init_db()
    db = get_settings().database_url
    if args.remove:
        print(f"Removed {remove_generated()} generated review(s) from {db}")
    else:
        print(f"Added {add_generated()} generated review(s) to {db}")
        print("They are stored apart from real reviews and shown only on the Suspicious reviews page.")


if __name__ == "__main__":
    main()
