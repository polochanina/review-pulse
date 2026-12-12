"""LLM report as a fixed workflow (not an agent):

    gather (SQL analytics) -> write (LLM) -> check (every number grounded?) --fail--> write (with feedback)
                                                                     \\--pass/max attempts--> save
The grounding check is a cheap, deterministic guardrail against hallucinated metrics - the most damaging
failure mode for a client-facing report.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.orm import Session

from reviewpulse import analytics, prompts
from reviewpulse.db import Report, session_scope
from reviewpulse.llm import chat_model, model_id, text_of
from reviewpulse.tracing import run_config

MAX_ATTEMPTS = 2

# ------------------------------------------------------------------ grounding check

_DATE_RE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
_NUM_RE = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)?(?![\w])")


def _collect_numbers(obj, acc: set[float]) -> set[float]:
    if isinstance(obj, bool):
        return acc
    if isinstance(obj, int | float):
        acc.add(float(obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k.lstrip("-").isdigit():  # e.g. rating_distribution keys "1".."5"
                acc.add(float(k))
            _collect_numbers(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _collect_numbers(v, acc)
    return acc


def find_unsupported_numbers(text: str, source: dict) -> list[str]:
    """Numbers in `text` that don't match any number in `source` (allowing rounding to 0/1 decimals).

    Ignored: dates, years, and small integers 0-10 (list ordinals, star levels, 'top 3').
    """
    allowed = _collect_numbers(source, set())
    allowed |= {abs(x) for x in allowed}
    cleaned = _DATE_RE.sub(" ", text)
    bad = []
    for m in _NUM_RE.finditer(cleaned):
        raw = m.group(0)
        val = abs(float(raw.replace(",", ".")))
        if val.is_integer() and (val <= 10 or 1990 <= val <= 2100):
            continue
        if any(abs(val - a) <= 0.051 or abs(val - round(a)) < 1e-9 for a in allowed):
            continue
        bad.append(raw)
    return sorted(set(bad))


# ------------------------------------------------------------------ workflow


def _comparable_competitors(s: Session, target: dict, days: int) -> list[dict]:
    """Only what can be set against the target: cafés with reviews in the period, and only the aspects the
    target has a share for. The writer cannot discuss what it is not given."""
    if not target["review_count"]:
        return []
    ours = {a for a, v in target["aspects"].items() if v["negative_share_pct"] is not None}
    rows = []
    for c in analytics.compare_locations(s, days):
        if c["location_key"] != target["location_key"] and c["avg_rating"] is not None:
            shares = {a: v for a, v in c["aspect_negative_share_pct"].items() if a in ours}
            rows.append({**c, "aspect_negative_share_pct": shares})
    return rows


def _gather(s: Session, key: str, days: int) -> dict:
    target = analytics.location_stats(s, key, days)
    return {
        "target": target,
        "competitors": _comparable_competitors(s, target, days),
        "monthly_trend": analytics.rating_trend(s, key, months=6),
        "sample_negative_reviews": analytics.search_reviews(s, key, sentiment="negative", days=days, limit=6),
        "sample_positive_reviews": analytics.search_reviews(s, key, sentiment="positive", days=days, limit=4),
    }


def _write(data: dict, location_key: str, attempt: int, model: str | None, feedback: tuple | None) -> str:
    t = data["target"]
    period = f"{t['period']['start']} – {t['period']['end']}"
    system = prompts.load("report").format(location_name=t["name"], period=period)
    user = "DATA:\n```json\n" + json.dumps(data, ensure_ascii=False, indent=1) + "\n```"
    if feedback:
        unsupported, previous = feedback
        user += (
            "\n\nYour previous draft contained numbers that are NOT in the data: "
            f"{unsupported}. Rewrite the report using only numbers present in the data.\n\n"
            f"Previous draft:\n{previous}"
        )
    llm = chat_model("smart", model, max_tokens=8000)
    msg = llm.invoke(
        [SystemMessage(system), HumanMessage(user)],
        config=run_config("report_write", location=location_key, attempt=attempt),
    )
    return text_of(msg)


def generate_report(location_key: str, days: int = 30, model: str | None = None) -> dict:
    """Write a report, rewriting once if it contains numbers not in the data, then save it.

    Returns {data, draft, unsupported, attempts, report_id}.
    """
    with session_scope() as s:
        loc_id = analytics._loc(s, location_key).id  # validate early with a helpful error
        data = _gather(s, location_key, days)

    draft, unsupported, feedback = "", [], None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        draft = _write(data, location_key, attempt, model, feedback)
        unsupported = find_unsupported_numbers(draft, data)
        if not unsupported:
            break
        feedback = (unsupported, draft)

    t = data["target"]
    with session_scope() as s:
        row = Report(
            location_id=loc_id,
            period_start=datetime.fromisoformat(t["period"]["start"]),
            period_end=datetime.fromisoformat(t["period"]["end"]),
            content_md=draft,
            stats=data,
            check_passed=not unsupported,
            unsupported_numbers=unsupported,
            model=model_id("smart", model),
        )
        s.add(row)
        s.flush()
        report_id = row.id
    return {"data": data, "draft": draft, "unsupported": unsupported, "attempts": attempt, "report_id": report_id}
