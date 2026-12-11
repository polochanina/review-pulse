"""Current Google rating of the larger chains that some locations belong to.

Only the rating snapshot is scraped (no chain reviews). ops/fetch_chain_ratings.py writes it to
data/raw/chain_ratings.json; data/fixtures/ holds a synthetic stand-in.
"""

from __future__ import annotations

import json
from typing import Any

from reviewpulse.config import get_settings
from reviewpulse.places import ChainConfig, PlaceConfig

FILE_NAME = "chain_ratings.json"


def summarize(chain: ChainConfig, place: PlaceConfig, results: list[dict[str, Any]]) -> dict | None:
    """Review-weighted rating over all branches found. Google has no chain-level rating, so we derive one.

    Returns None if fewer than two rated branches match (then there is no chain to compare with).
    """
    branches = {}
    for r in results:
        if chain.match.lower() in (r.get("name") or "").lower() and r.get("rating") and r.get("reviews"):
            branches[r.get("google_id") or r.get("place_id")] = r
    if len(branches) < 2:
        return None
    total = sum(b["reviews"] for b in branches.values())
    own = branches.get(place.google_id)
    return {
        "chain_name": chain.name,
        "chain_rating": round(sum(b["rating"] * b["reviews"] for b in branches.values()) / total, 2),
        "chain_reviews": total,
        "branches": len(branches),
        "location_rating": own["rating"] if own else None,
        "location_reviews": own["reviews"] if own else None,
    }


def load_chain_ratings() -> dict[str, dict]:
    """Snapshot per location_key; real data wins over the fixture. Empty if neither file exists."""
    data_dir = get_settings().data_dir
    for sub, synthetic in (("raw", False), ("fixtures", True)):
        path = data_dir / sub / FILE_NAME
        if path.exists():
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            return {
                key: {**row, "as_of": snapshot["as_of"], "synthetic": synthetic}
                for key, row in snapshot["locations"].items()
            }
    return {}
