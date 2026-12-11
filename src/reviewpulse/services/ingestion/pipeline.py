"""Ingestion use case: fetch -> upsert new reviews. Tagging runs afterwards (services.tagging.tag_pending)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select

from reviewpulse.db import Location, Review, session_scope
from reviewpulse.places import load_places
from reviewpulse.services.ingestion.sources import ReviewSource, get_source, normalize

log = logging.getLogger(__name__)


@dataclass
class IngestResult:
    location_key: str
    fetched: int
    new: int


def ingest(
    location_keys: list[str] | None = None,
    source: str | ReviewSource = "file",
    limit: int = 200,
) -> list[IngestResult]:
    places = load_places()
    keys = location_keys or [p.key for p in places.locations]
    src = get_source(source) if isinstance(source, str) else source
    results = []
    for key in keys:
        place = places.by_key(key)
        raw = src.fetch_raw(place, limit)
        reviews = normalize(raw, key)
        new_ids = _upsert(key, reviews)
        res = IngestResult(key, len(reviews), len(new_ids))
        log.info("ingested %s", res)
        results.append(res)
    return results


def _upsert(location_key: str, reviews) -> list[str]:
    """Insert unseen reviews; refresh owner replies on known ones. Returns ids of new reviews."""
    new_ids: list[str] = []
    with session_scope() as s:
        loc = s.scalar(select(Location).where(Location.key == location_key))
        existing = {r.id: r for r in s.scalars(select(Review).where(Review.id.in_([x.review_id for x in reviews])))}
        for r in reviews:
            row = existing.get(r.review_id)
            if row is not None:
                if r.owner_reply:  # a source without a reply must not erase one the owner recorded here
                    row.owner_reply, row.owner_reply_at = r.owner_reply, r.owner_reply_at
                continue
            s.add(
                Review(
                    id=r.review_id,
                    location_id=loc.id,
                    author=r.author,
                    rating=r.rating,
                    text=r.text,
                    published_at=r.published_at,
                    owner_reply=r.owner_reply,
                    owner_reply_at=r.owner_reply_at,
                    source=r.source,
                )
            )
            new_ids.append(r.review_id)
    return new_ids
