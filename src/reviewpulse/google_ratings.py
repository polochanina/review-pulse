"""All-time Google Maps rating of each configured café, as saved with its fetched reviews.

It covers every rating Google has for the place, not only the reviews we loaded. Real data in data/raw/ wins
over the synthetic fixtures, as for the reviews themselves.
"""

from __future__ import annotations

from reviewpulse.places import load_places
from reviewpulse.services.ingestion.sources import FileSource


def load_google_ratings() -> dict[str, dict]:
    """{location_key: {"rating", "reviews"}}; a café without a saved rating is left out."""
    source = FileSource()
    out = {}
    for place in load_places().locations:
        found = source.fetch_raw(place, limit=0)
        if found and found[0].get("rating"):
            out[place.key] = {"rating": found[0]["rating"], "reviews": found[0].get("reviews")}
    return out
