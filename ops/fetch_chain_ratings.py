"""Snapshot the current Google rating of each configured chain into data/raw/chain_ratings.json (git-ignored).

    python ops/fetch_chain_ratings.py

One Outscraper place search per chain; no review texts are fetched.
"""

from __future__ import annotations

import json
import sys
from datetime import date

from reviewpulse.chains import FILE_NAME, summarize
from reviewpulse.config import get_settings
from reviewpulse.places import load_places
from reviewpulse.services.ingestion.sources import OutscraperSource


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    src = OutscraperSource()
    rows = {}
    for place in load_places().locations:
        if not place.chain:
            continue
        print(f"→ {place.chain.name} …", flush=True)
        results = src.search_places(place.chain.query)
        for r in results:
            print(
                f"    {r.get('name')} | {r.get('address')} | {r.get('rating')} ({r.get('reviews')}) {r.get('website')}"
            )
        row = summarize(place.chain, place, results)
        if row:
            rows[place.key] = row
        print(f"  {row or 'fewer than two branches matched, skipped'}")

    out = get_settings().data_dir / "raw" / FILE_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {"as_of": date.today().isoformat(), "locations": rows}
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {len(rows)} chain rating(s) to {out}")


if __name__ == "__main__":
    main()
