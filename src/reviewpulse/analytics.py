"""Read-side analytics over tagged reviews. Pure functions taking a Session.

Used by three consumers: the agent's tools, the report, and the dashboard API. Keeping the agent on
parameterised functions (not free-form SQL) makes it safe, cheap, and evaluable (we can assert which tool
was called with which args). Volumes are small (hundreds-thousands of reviews per location), so
aggregations are done in Python for clarity.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from reviewpulse.chains import load_chain_ratings
from reviewpulse.config import get_settings
from reviewpulse.db import DisputeCase, Location, ReplyDraft, Report, Review
from reviewpulse.models import Aspect
from reviewpulse.samples import SAMPLE_PREFIX
from reviewpulse.signals import find_signals


class ToolInputError(ValueError):
    """Raised for bad arguments; surfaced to the agent as a tool error so it can self-correct."""


def _loc(s: Session, key: str) -> Location:
    loc = s.scalar(select(Location).where(Location.key == key))
    if loc is None:
        known = s.scalars(select(Location.key)).all()
        raise ToolInputError(f"Unknown location_key '{key}'. Valid keys: {known}")
    return loc


def _window(days: int | None, end: datetime | None = None) -> tuple[datetime | None, datetime]:
    end = end or get_settings().now()
    return (end - timedelta(days=days) if days else None), end


def _reviews(s: Session, loc: Location, start: datetime | None, end: datetime) -> list[Review]:
    q = (
        select(Review)
        .where(Review.location_id == loc.id, Review.published_at <= end)
        .options(selectinload(Review.tags), selectinload(Review.aspects))
    )
    if start is not None:
        q = q.where(Review.published_at > start)
    return list(s.scalars(q))


def _first_review_at(s: Session, loc: Location) -> datetime | None:
    return s.scalar(select(func.min(Review.published_at)).where(Review.location_id == loc.id))


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _avg(values: list[int]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _aspect_breakdown(reviews: list[Review]) -> dict:
    counts: dict[str, Counter] = defaultdict(Counter)
    for r in reviews:
        for a in r.aspects:
            counts[a.aspect][a.sentiment] += 1
    out = {}
    for aspect in Aspect:
        c = counts.get(aspect.value, Counter())
        n = sum(c.values())
        if n:
            out[aspect.value] = {
                "mentions": n,
                "positive": c["positive"],
                "negative": c["negative"],
                "mixed": c["mixed"],
                "negative_share_pct": _pct(c["negative"], n),
                "positive_share_pct": _pct(c["positive"], n),
            }
    return out


# ---------------------------------------------------------------- tools


def list_locations(s: Session) -> list[dict]:
    rows = s.execute(
        select(
            Location,
            func.count(Review.id),
            func.avg(Review.rating),
            func.coalesce(func.sum(case((Review.id.like("syn-%"), 1), else_=0)), 0),
        )
        .outerjoin(Review, Review.location_id == Location.id)
        .group_by(Location.id)
        .order_by(Location.is_target.desc(), Location.name)
    ).all()
    real = Review.id.not_like(f"{SAMPLE_PREFIX}%")
    real_stats = {
        loc_id: (n, avg)
        for loc_id, n, avg in s.execute(
            select(Review.location_id, func.count(Review.id), func.avg(Review.rating))
            .where(real)
            .group_by(Review.location_id)
        )
    }
    return [
        {
            "location_key": loc.key,
            "name": loc.name,
            "is_target": loc.is_target,
            "reviews_in_db": n,
            "synthetic": bool(n_syn),  # demo fixtures (ids start with "syn-"), not real reviews
            "avg_rating_all_time": round(float(avg), 2) if avg is not None else None,
            "sample_count": n - real_stats.get(loc.id, (0, None))[0],  # injected demo fakes (see samples.py)
            "avg_rating_without_samples": round(float(real_stats[loc.id][1]), 2) if loc.id in real_stats else None,
        }
        for loc, n, avg, n_syn in rows
    ]


def location_stats(s: Session, location_key: str, days: int = 90) -> dict:
    loc = _loc(s, location_key)
    start, end = _window(days)
    cur = _reviews(s, loc, start, end)
    # A previous-period comparison is only honest if the location already had reviews before that window began.
    # A young location (e.g. 2 weeks old) must not show "change vs the previous 30/90 days".
    first = _first_review_at(s, loc)
    comparable = bool(start and first and first <= start - timedelta(days=days))
    prev = _reviews(s, loc, start - timedelta(days=days), start) if comparable else []
    ratings = [r.rating for r in cur]
    tagged = [r for r in cur if r.tags]
    with_text = [r for r in cur if (r.text or "").strip()]
    sentiments = Counter(r.tags.overall_sentiment for r in tagged)
    cur_avg, prev_avg = _avg(ratings), _avg([r.rating for r in prev])
    return {
        "location_key": loc.key,
        "name": loc.name,
        "is_target": loc.is_target,
        # current Google rating of this location vs the larger chain it belongs to (None if independent)
        "own_chain": load_chain_ratings().get(loc.key),
        "period": {"days": days, "start": start.date().isoformat() if start else None, "end": end.date().isoformat()},
        "review_count": len(cur),
        "avg_rating": cur_avg,
        "rating_distribution": {str(k): ratings.count(k) for k in range(1, 6)},
        "first_review_date": first.date().isoformat() if first else None,
        "history_days": (end - first).days if first else 0,
        "comparison_available": comparable,
        "previous_period": {"review_count": len(prev), "avg_rating": prev_avg, "aspects": _aspect_breakdown(prev)}
        if comparable
        else None,
        "avg_rating_change": round(cur_avg - prev_avg, 2) if cur_avg is not None and prev_avg is not None else None,
        "sentiment_share_pct": {k: _pct(v, len(tagged)) for k, v in sentiments.items()},
        "aspects": _aspect_breakdown(cur),
        "reviews_with_text": len(with_text),
        "owner_reply_rate_pct": _pct(sum(1 for r in with_text if r.owner_reply), len(with_text)),
        "open_needs_reply": sum(1 for r in tagged if r.tags.needs_reply and not r.owner_reply),
        "high_urgency_open": sum(1 for r in tagged if r.tags.urgency == "high" and not r.owner_reply),
        "suspicious_count": sum(1 for r in tagged if r.tags.suspicious),
        "untagged_count": len(cur) - len(tagged),
    }


def search_reviews(
    s: Session,
    location_key: str | None = None,
    aspect: str | None = None,
    sentiment: str | None = None,
    days: int | None = None,
    min_rating: int | None = None,
    max_rating: int | None = None,
    text_query: str | None = None,
    needs_reply: bool | None = None,
    limit: int = 8,
) -> list[dict]:
    if aspect and aspect not in {a.value for a in Aspect}:
        raise ToolInputError(f"Unknown aspect '{aspect}'. Valid: {[a.value for a in Aspect]}")
    start, end = _window(days)
    q = (
        select(Review)
        .join(Location)
        .where(Review.published_at <= end)
        .options(selectinload(Review.tags), selectinload(Review.aspects), selectinload(Review.location))
        .order_by(Review.published_at.desc())
    )
    if location_key:
        q = q.where(Location.id == _loc(s, location_key).id)
    if start is not None:
        q = q.where(Review.published_at > start)
    if min_rating:
        q = q.where(Review.rating >= min_rating)
    if max_rating:
        q = q.where(Review.rating <= max_rating)
    if text_query:
        q = q.where(Review.text.ilike(f"%{text_query}%"))
    out = []
    for r in s.scalars(q):
        aspects = {a.aspect: a.sentiment for a in r.aspects}
        if aspect and aspect not in aspects:
            continue
        if sentiment:
            actual = aspects.get(aspect) if aspect else (r.tags.overall_sentiment if r.tags else None)
            if actual != sentiment:
                continue
        if needs_reply is not None and (not r.tags or (r.tags.needs_reply and not r.owner_reply) != needs_reply):
            continue
        out.append(
            {
                "review_id": r.id,
                "location_key": r.location.key,
                "date": r.published_at.date().isoformat(),
                "rating": r.rating,
                "text": (r.text or "")[:500],
                "summary_en": r.tags.summary_en if r.tags else None,
                "overall_sentiment": r.tags.overall_sentiment if r.tags else None,
                "aspects": aspects,
                "urgency": r.tags.urgency if r.tags else None,
                "owner_replied": bool(r.owner_reply),
            }
        )
        if len(out) >= min(limit, 25):
            break
    return out


def compare_locations(s: Session, days: int = 90, aspect: str | None = None) -> list[dict]:
    if aspect and aspect not in {a.value for a in Aspect}:
        raise ToolInputError(f"Unknown aspect '{aspect}'. Valid: {[a.value for a in Aspect]}")
    start, end = _window(days)
    chains = load_chain_ratings()
    rows = []
    for loc in s.scalars(select(Location).order_by(Location.is_target.desc(), Location.name)):
        cur = _reviews(s, loc, start, end)
        row = {
            "location_key": loc.key,
            "name": loc.name,
            "is_target": loc.is_target,
            "review_count": len(cur),
            "avg_rating": _avg([r.rating for r in cur]),
            "own_chain": chains.get(loc.key),
        }
        breakdown = _aspect_breakdown(cur)
        if aspect:
            row[aspect] = breakdown.get(aspect, {"mentions": 0})
        else:
            row["aspect_negative_share_pct"] = {k: v["negative_share_pct"] for k, v in breakdown.items()}
        rows.append(row)
    return rows


def rating_trend(s: Session, location_key: str, months: int = 6, aspect: str | None = None) -> list[dict]:
    loc = _loc(s, location_key)
    end = get_settings().now()
    start = (end.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    buckets: dict[str, list[Review]] = defaultdict(list)
    for r in _reviews(s, loc, start, end):
        buckets[r.published_at.strftime("%Y-%m")].append(r)
    out = []
    for month in sorted(buckets):
        rs = buckets[month]
        row = {"month": month, "review_count": len(rs), "avg_rating": _avg([r.rating for r in rs])}
        if aspect:
            ab = _aspect_breakdown(rs).get(aspect)
            row[f"{aspect}_mentions"] = ab["mentions"] if ab else 0
            row[f"{aspect}_negative_share_pct"] = ab["negative_share_pct"] if ab else None
        out.append(row)
    return out


# ---------------------------------------------------------------- overview brief

_MIN_MENTIONS = 2  # an aspect needs at least this many mentions before we call it a strength or a problem
_LOW_CONFIDENCE_BELOW = 5  # fewer reviews than this in the window: say so instead of drawing conclusions
_ACTIONS = {
    "wait_time": "Review staffing at peak hours; guests mention queues and waiting.",
    "service": "Brief the team on guest handling; service is being criticised.",
    "price": "Check pricing and portion perception; consider a visible value item.",
    "cleanliness": "Audit hygiene and food-handling routines now; cleanliness complaints are the riskiest kind.",
    "food": "Check product quality and consistency on the dishes guests name.",
    "coffee": "Check espresso calibration and training; coffee is being criticised.",
    "ambience": "Look at noise, seating and music at busy times.",
}


def _label(aspect: str) -> str:
    return aspect.replace("_", " ")


def _competitor_view(s: Session, location_key: str, mine: float | None, days: int) -> tuple[dict, dict]:
    """Competitors' rating (review-weighted), this location's rank, and their mean negative share per aspect."""
    others = [r for r in compare_locations(s, days) if r["location_key"] != location_key]
    rated = [r for r in others if r["review_count"]]
    n = sum(r["review_count"] for r in rated)
    others_avg = round(sum(r["avg_rating"] * r["review_count"] for r in rated) / n, 2) if n else None
    ratings = sorted([r["avg_rating"] for r in rated] + ([mine] if mine is not None else []), reverse=True)
    peer_neg: dict[str, list[float]] = defaultdict(list)
    for r in others:
        for a, v in (r.get("aspect_negative_share_pct") or {}).items():
            if v is not None:
                peer_neg[a].append(v)
    competitors = {
        "avg_rating": others_avg,
        "rank": ratings.index(mine) + 1 if mine is not None else None,
        "of": len(ratings),
        "locations": [{k: r[k] for k in ("location_key", "name", "review_count", "avg_rating")} for r in others],
    }
    return competitors, {a: round(sum(v) / len(v), 1) for a, v in peer_neg.items()}


def location_brief(s: Session, location_key: str, days: int = 30) -> dict:
    """Owner-facing summary of ONE location: current state, comparison with nearby competitors, highlights,
    attention points with recommended actions. Rule-based on the same numbers as the rest of the app, so every
    figure is traceable and it works without an LLM."""
    st = location_stats(s, location_key, days)
    mine, chg = st["avg_rating"], st["avg_rating_change"]
    competitors, competitor_neg = _competitor_view(s, location_key, mine, days)
    low = st["review_count"] < _LOW_CONFIDENCE_BELOW
    highlights: list[str] = []
    attention: list[dict] = []

    def flag(kind: str, text: str, action: str) -> None:
        attention.append({"kind": kind, "text": text, "action": action})

    if mine is not None and competitors["avg_rating"] is not None and not low:
        diff = round(mine - competitors["avg_rating"], 2)
        if diff >= 0.2:
            highlights.append(f"Rating {mine} beats nearby competitors ({competitors['avg_rating']}).")
        elif diff <= -0.2:
            flag(
                "rating_vs_competitors",
                f"Rating {mine} is below nearby competitors ({competitors['avg_rating']}).",
                "Look at what the best-rated competitor does differently.",
            )
    if chg is not None and not low:
        if chg >= 0.3:
            highlights.append(f"Rating is up {chg} vs the previous {days} days.")
        elif chg <= -0.3:
            flag(
                "rating_drop",
                f"Rating fell {abs(chg)} vs the previous {days} days.",
                "Read this period's negative reviews and find the common cause.",
            )

    for a, v in st["aspects"].items():
        if v["mentions"] < _MIN_MENTIONS:
            continue
        if v["positive_share_pct"] >= 70:
            highlights.append(f"Guests praise {_label(a)}: {v['positive']} of {v['mentions']} mentions positive.")
        if v["negative_share_pct"] >= 30:
            vs = f" Competitors: {competitor_neg[a]}%." if a in competitor_neg else ""
            flag(
                f"aspect:{a}",
                f"{_label(a).capitalize()}: {v['negative']} of {v['mentions']} mentions negative "
                f"({v['negative_share_pct']}%).{vs}",
                _ACTIONS[a],
            )

    if st["high_urgency_open"]:
        attention.insert(
            0,
            {
                "kind": "urgent",
                "text": f"{st['high_urgency_open']} high-urgency review(s) without a reply.",
                "action": "Reply to these first (Reply inbox).",
            },
        )
    elif st["open_needs_reply"]:
        flag(
            "replies",
            f"{st['open_needs_reply']} review(s) waiting for a reply.",
            "Draft and approve replies in the Reply inbox.",
        )
    open_suspects = sum(1 for x in suspects(s, location_key) if x["is_open"])  # all-time, not just this period
    if open_suspects:
        attention.insert(
            0,
            {
                "kind": "suspicious",
                "text": f"{open_suspects} review(s) may be fake or break Google's rules.",
                "action": "Check them on the Suspicious reviews page.",
            },
        )
    if low:
        flag(
            "low_data",
            f"Only {st['review_count']} review(s) in the last {days} days; treat trends as tentative.",
            "Invite happy guests to leave a review.",
        )

    return {
        "location_key": st["location_key"],
        "name": st["name"],
        "days": days,
        "state": {
            **{
                k: st[k]
                for k in (
                    "avg_rating",
                    "review_count",
                    "avg_rating_change",
                    "comparison_available",
                    "history_days",
                    "first_review_date",
                    "owner_reply_rate_pct",
                    "open_needs_reply",
                    "high_urgency_open",
                )
            },
            "low_confidence": low,
        },
        "competitors": competitors,
        "own_chain": st["own_chain"],
        "highlights": highlights,
        "attention": attention,
        "open_suspects": open_suspects,
    }


# ---------------------------------------------------------------- suspicious reviews and reply inbox

_URGENCY_RANK = {"high": 0, "medium": 1, "low": 2}


def location_signals(s: Session, loc: Location) -> dict[str, list[str]]:
    return find_signals(list(s.scalars(select(Review).where(Review.location_id == loc.id))))


def _all_reviews(s: Session, loc: Location) -> list[Review]:
    return sorted(_reviews(s, loc, None, get_settings().now()), key=lambda r: r.published_at, reverse=True)


def _suspect_view(r: Review, signals: list[str], case: DisputeCase | None) -> dict:
    status = case.status if case else None
    # The owner's "not fake" overrides both the tagger and the automatic signals.
    flagged = status != "dismissed" and (bool(signals) or bool(r.tags and r.tags.suspicious))
    verdict = case.verdict if case else None
    # Open = still waiting for the owner: not reported or dismissed, and not judged "just reply".
    is_open = status not in ("reported", "dismissed") and verdict != "reply" and (flagged or verdict == "report")
    return {
        "review_id": r.id,
        "date": r.published_at.date().isoformat(),
        "rating": r.rating,
        "text": r.text or "",
        "summary_en": r.tags.summary_en if r.tags else None,
        "owner_replied": bool(r.owner_reply),
        "flagged": flagged,
        "suspicious_reason": r.tags.suspicious_reason if r.tags and r.tags.suspicious else None,
        "tagged_suspicious": bool(r.tags and r.tags.suspicious),
        "signals": signals,
        "is_sample": r.id.startswith(SAMPLE_PREFIX),
        "is_open": is_open,
        "case": None
        if case is None
        else {
            "status": case.status,
            "verdict": case.verdict,
            "category": case.category,
            "confidence": case.confidence,
            "reasoning": case.reasoning,
            "evidence": case.evidence or [],
            "request_text": case.request_text,
            "reported_at": case.reported_at.date().isoformat() if case.reported_at else None,
        },
    }


def _views(s: Session, loc: Location) -> list[tuple[Review, dict]]:
    reviews = _all_reviews(s, loc)
    signals = find_signals(reviews)
    cases = {c.review_id: c for c in s.scalars(select(DisputeCase).join(Review).where(Review.location_id == loc.id))}
    return [(r, _suspect_view(r, signals.get(r.id, []), cases.get(r.id))) for r in reviews]


def suspects(s: Session, location_key: str, include: str | None = None) -> list[dict]:
    """Flagged reviews and reviews with a dispute case, open ones first. `include` adds one more review
    (the owner clicked "Report review" on it)."""
    found = [v for r, v in _views(s, _loc(s, location_key)) if v["flagged"] or v["case"] or r.id == include]
    return sorted(found, key=lambda v: (v["review_id"] != include, not v["is_open"]))


def inbox(s: Session, location_key: str, limit: int = 25) -> list[dict]:
    """Unanswered reviews that need a reply or may be fake. Suspected fakes first, then by urgency, then newest."""
    items = []
    for r, v in _views(s, _loc(s, location_key)):
        needs_reply = bool(r.tags and r.tags.needs_reply)
        if r.owner_reply or not (needs_reply or v["is_open"]):
            continue
        items.append(
            {
                **{k: v[k] for k in ("review_id", "date", "rating", "text", "summary_en", "signals", "is_sample")},
                "aspects": {a.aspect: a.sentiment for a in r.aspects},
                "urgency": r.tags.urgency if r.tags else None,
                "is_suspect": v["is_open"],
                "suspicious_reason": v["suspicious_reason"],
                "dispute_status": v["case"]["status"] if v["case"] else None,
            }
        )
    # `items` is already newest first and the sort is stable
    items.sort(key=lambda x: (not x["is_suspect"], _URGENCY_RANK.get(x["urgency"], 3)))
    return items[:limit]


# ---------------------------------------------------------------- tables (data page, social posts)


def praise_reviews(s: Session, location_key: str, limit: int = 10, days: int = 365) -> list[dict]:
    """Recent genuine 4-5 star reviews with text: the only material social posts may be written from."""
    start, end = _window(days)
    out = []
    for r, v in _views(s, _loc(s, location_key)):
        if r.published_at <= start or r.rating < 4 or not (r.text or "").strip():
            continue
        if v["flagged"] or v["is_sample"] or not r.tags or r.tags.overall_sentiment != "positive":
            continue
        out.append({"review_id": r.id, "date": v["date"], "rating": r.rating, "text": r.text[:500]})
        if len(out) >= limit:
            break
    return out


def reply_state(r: Review, draft: ReplyDraft | None, needs_reply: bool) -> tuple[str, str]:
    """(reply status, reply text) of a review, given its latest draft."""
    if r.owner_reply:
        return "replied", r.owner_reply
    if draft:
        if draft.status == "approved":
            return "approved draft", draft.final_text or draft.draft
        return "draft", draft.draft
    return ("needs reply" if needs_reply else "no reply needed"), ""


def review_table(s: Session) -> list[dict]:
    """Every review with its labels and reply, newest first. No reviewer names."""
    drafts: dict[str, ReplyDraft] = {}
    for d in s.scalars(select(ReplyDraft).order_by(ReplyDraft.id)):
        drafts[d.review_id] = d  # the latest draft wins
    rows = []
    for loc in s.scalars(select(Location).order_by(Location.is_target.desc(), Location.name)):
        for r, v in _views(s, loc):
            status, reply = reply_state(r, drafts.get(r.id), bool(r.tags and r.tags.needs_reply))
            rows.append(
                {
                    "review_id": r.id,
                    "date": v["date"],
                    "location_key": loc.key,
                    "cafe": loc.name,
                    "rating": r.rating,
                    "text": r.text or "",
                    "topics": {a.aspect: a.sentiment for a in r.aspects},
                    "sentiment": r.tags.overall_sentiment if r.tags else None,
                    "urgency": r.tags.urgency if r.tags else None,
                    "reply_status": status,
                    "reply": reply,
                    "suspicious": v["flagged"],
                    "sample": v["is_sample"],
                }
            )
    return sorted(rows, key=lambda x: x["date"], reverse=True)


def report_history(s: Session) -> list[dict]:
    """One row of headline metrics per generated report, newest first, read from the data saved with it."""
    rows = []
    for rep in s.scalars(select(Report).options(selectinload(Report.location)).order_by(Report.id.desc())):
        t = (rep.stats or {}).get("target", {})
        sentiment = t.get("sentiment_share_pct", {})
        rows.append(
            {
                "report_id": rep.id,
                "created": rep.created_at.strftime("%Y-%m-%d %H:%M"),
                "cafe": rep.location.name,
                "period_start": rep.period_start.date().isoformat(),
                "period_end": rep.period_end.date().isoformat(),
                "reviews": t.get("review_count"),
                "avg_rating": t.get("avg_rating"),
                "rating_change": t.get("avg_rating_change"),
                "positive_pct": sentiment.get("positive", 0.0) if sentiment else None,
                "negative_pct": sentiment.get("negative", 0.0) if sentiment else None,
                "reply_rate_pct": t.get("owner_reply_rate_pct"),
                "open_replies": t.get("open_needs_reply"),
                "high_urgency": t.get("high_urgency_open"),
                "suspicious": t.get("suspicious_count"),
                "numbers_checked": rep.check_passed,
            }
        )
    return rows
