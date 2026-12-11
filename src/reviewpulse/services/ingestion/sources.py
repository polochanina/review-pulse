"""Review sources. All of them return Outscraper-shaped raw payloads, parsed by one normaliser.

- OutscraperSource: live Google Maps reviews via the Outscraper API (needs OUTSCRAPER_API_KEY).
- FileSource: reads data/raw/<key>.json (a saved Outscraper response) or falls back to data/fixtures/.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx

from reviewpulse.config import get_settings
from reviewpulse.models import ReviewIn
from reviewpulse.places import PlaceConfig

log = logging.getLogger(__name__)

OUTSCRAPER_URL = "https://api.app.outscraper.com/maps/reviews-v3"
OUTSCRAPER_SEARCH_URL = "https://api.app.outscraper.com/maps/search-v3"


class ReviewSource(Protocol):
    name: str

    def fetch_raw(self, place: PlaceConfig, limit: int) -> list[dict[str, Any]]: ...


class OutscraperSource:
    name = "outscraper"

    def __init__(self, api_key: str | None = None, timeout: float = 120.0):
        self.api_key = api_key or get_settings().outscraper_api_key
        if not self.api_key:
            raise RuntimeError("OUTSCRAPER_API_KEY is not set; use source='file' or add the key to .env")
        self.timeout = timeout

    def fetch_raw(self, place: PlaceConfig, limit: int) -> list[dict[str, Any]]:
        params = {
            "query": place.google_id,
            "reviewsLimit": limit,
            "sort": "newest",
        }
        return self._get(OUTSCRAPER_URL, params)

    def search_places(self, query: str, limit: int = 40) -> list[dict[str, Any]]:
        """Google Maps places matching a text query, with their current rating and review count (no review texts)."""
        return self._get(OUTSCRAPER_SEARCH_URL, {"query": query, "limit": limit})

    def _get(self, url: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        # synchronous requests routinely outlast the HTTP timeout, so run async and poll
        params = {**params, "async": "true"}
        headers = {"X-API-KEY": self.api_key}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            body = resp.json()
            # Async job: poll its results_location. Pending poll responses omit that URL, so keep the first one.
            results_url = body.get("results_location")
            deadline = time.monotonic() + 1800
            while body.get("status") == "Pending" and results_url:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Outscraper job did not finish in 30 minutes: {results_url}")
                time.sleep(5)
                body = client.get(results_url, headers=headers).json()
        return _flatten(body.get("data", []))


class FileSource:
    name = "file"

    def __init__(self, raw_dir: Path | None = None, fixtures_dir: Path | None = None):
        data_dir = get_settings().data_dir
        self.raw_dir = raw_dir or data_dir / "raw"
        self.fixtures_dir = fixtures_dir or data_dir / "fixtures"

    def fetch_raw(self, place: PlaceConfig, limit: int) -> list[dict[str, Any]]:
        for d in (self.raw_dir, self.fixtures_dir):
            path = d / f"{place.key}.json"
            if path.exists():
                data = _flatten(json.loads(path.read_text(encoding="utf-8")))
                for p in data:
                    p["reviews_data"] = (p.get("reviews_data") or [])[:limit]
                return data
        log.warning("No raw file for %s in %s or %s", place.key, self.raw_dir, self.fixtures_dir)
        return []


def get_source(name: str) -> ReviewSource:
    if name == "outscraper":
        return OutscraperSource()
    if name == "file":
        return FileSource()
    raise ValueError(f"unknown source {name!r}")


def _flatten(data: Any) -> list[dict[str, Any]]:
    """Outscraper returns either [place, ...] or [[place, ...], ...] (one list per query)."""
    if isinstance(data, dict):
        return [data]
    out: list[dict[str, Any]] = []
    for item in data or []:
        if isinstance(item, list):
            out.extend(i for i in item if isinstance(i, dict))
        elif isinstance(item, dict):
            out.append(item)
    return out


def _ts(epoch: Any, text: Any = None) -> datetime | None:
    if epoch not in (None, ""):
        return datetime.fromtimestamp(int(epoch), tz=UTC).replace(tzinfo=None)
    if text:
        for fmt in ("%m/%d/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(str(text), fmt)
            except ValueError:
                continue
    return None


def normalize(raw_places: list[dict[str, Any]], location_key: str) -> list[ReviewIn]:
    """Map Outscraper review dicts to ReviewIn. Skips entries without id/rating/date."""
    out: list[ReviewIn] = []
    for place in raw_places:
        for r in place.get("reviews_data") or []:
            published = _ts(r.get("review_timestamp"), r.get("review_datetime_utc"))
            if not r.get("review_id") or not r.get("review_rating") or not published:
                continue
            out.append(
                ReviewIn(
                    review_id=str(r["review_id"]),
                    location_key=location_key,
                    author=r.get("author_title"),
                    rating=int(r["review_rating"]),
                    text=(r.get("review_text") or None),
                    published_at=published,
                    owner_reply=r.get("owner_answer") or None,
                    owner_reply_at=_ts(r.get("owner_answer_timestamp"), r.get("owner_answer_timestamp_datetime_utc")),
                )
            )
    return out
