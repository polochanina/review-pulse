"""Non-LLM signals that reviews may be a coordinated or copy-pasted attack. Pure functions.

Both only look at low-rated reviews. A signal means "look at this", never "this is fake": a real bad day also
produces a burst of complaints, so the dispute assistant treats signals as supporting evidence only.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import timedelta
from difflib import SequenceMatcher
from typing import Protocol

LOW_RATING = 2
BURST_SIZE = 3
BURST_WINDOW = timedelta(hours=48)
DUPLICATE_RATIO = 0.85
MIN_DUPLICATE_CHARS = 40  # short texts ("Nie polecam") repeat naturally


class _Review(Protocol):
    id: str
    rating: int
    text: str | None
    published_at: object


def _normalise(text: str | None) -> str:
    return " ".join(re.findall(r"\w+", (text or "").casefold()))


def burst_signals(reviews: Sequence[_Review]) -> dict[str, str]:
    low = sorted((r for r in reviews if r.rating <= LOW_RATING), key=lambda r: r.published_at)
    sizes: dict[str, int] = {}
    for i, first in enumerate(low):
        window = [r for r in low[i:] if r.published_at - first.published_at <= BURST_WINDOW]
        if len(window) >= BURST_SIZE:
            for r in window:
                sizes[r.id] = max(sizes.get(r.id, 0), len(window))
    return {rid: f"One of {n} reviews rated {LOW_RATING}★ or lower within 48 hours" for rid, n in sizes.items()}


def duplicate_signals(reviews: Sequence[_Review]) -> dict[str, str]:
    low = [(r.id, _normalise(r.text)) for r in reviews if r.rating <= LOW_RATING]
    low = [(rid, text) for rid, text in low if len(text) >= MIN_DUPLICATE_CHARS]
    out: dict[str, str] = {}
    for i, (a_id, a) in enumerate(low):
        for b_id, b in low[i + 1 :]:
            if SequenceMatcher(None, a, b, autojunk=False).ratio() >= DUPLICATE_RATIO:
                out[a_id] = out[b_id] = "Text is nearly identical to another low-rated review"
    return out


def find_signals(reviews: Sequence[_Review]) -> dict[str, list[str]]:
    """{review_id: [signal, ...]} for the reviews of ONE location."""
    out: dict[str, list[str]] = {}
    for signals in (duplicate_signals(reviews), burst_signals(reviews)):
        for rid, text in signals.items():
            out.setdefault(rid, []).append(text)
    return out
