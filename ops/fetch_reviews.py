"""Pull REAL Google reviews via Outscraper into data/raw/<key>.json (git-ignored).

    python ops/fetch_reviews.py --limit 300            # all configured places
    python ops/fetch_reviews.py --only lajkonik-zablocie

Afterwards, load them with ops/seed.py (see README): it prefers data/raw/ over the synthetic fixtures.
Calling the API once and replaying from disk keeps Outscraper credits low while iterating.
"""

from __future__ import annotations

import argparse
import json

from reviewpulse.config import get_settings
from reviewpulse.places import load_places
from reviewpulse.services.ingestion.sources import OutscraperSource, normalize


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    out_dir = get_settings().data_dir / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = OutscraperSource()
    for place in load_places().locations:
        if args.only and place.key not in args.only:
            continue
        print(f"→ {place.name} ({place.google_id}) …", flush=True)
        raw = src.fetch_raw(place, args.limit)
        (out_dir / f"{place.key}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
        reviews = normalize(raw, place.key)
        rating = raw[0].get("rating") if raw else None
        print(f"  saved {len(reviews)} reviews (place rating {rating}, total {raw[0].get('reviews') if raw else '?'})")


if __name__ == "__main__":
    main()
