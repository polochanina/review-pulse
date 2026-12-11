"""Dispute-assistant eval: 20 labelled reviews, deterministic metrics (no judge model).

The metric that matters most is the false-positive rate: recommending a report for a genuine customer's
review. With only 20 cases this is a smoke gate, not a benchmark.

Run:  pytest evals/test_disputes.py -v -s
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

from reviewpulse.config import ROOT
from reviewpulse.places import load_places
from reviewpulse.services.agent.disputes import apply_guardrails, assess_raw, quote_in_text

CASES = [
    json.loads(line)
    for line in (ROOT / "evals" / "data" / "dispute_golden.jsonl").read_text("utf-8").splitlines()
    if line.strip()
]


@pytest.fixture(scope="module")
def results():
    business = load_places().brand.name

    def run(case):
        raw = assess_raw(case["text"], case["rating"], case["signals"], business)
        return case, raw, apply_guardrails(raw, case["text"])

    with ThreadPoolExecutor(5) as ex:
        out = list(ex.map(run, CASES))

    path = ROOT / "evals" / "results" / f"disputes_{datetime.now():%Y%m%dT%H%M%S}.json"
    rows = [{"id": c["id"], "expected": c["verdict"], "got": final.model_dump(mode="json")} for c, _, final in out]
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), "utf-8")
    for c, _, final in out:
        if final.verdict != c["verdict"] or (c["categories"] and final.category not in c["categories"]):
            print(f"\n{c['id']}: expected {c['verdict']} {c['categories']}, got {final.verdict} {final.category}")
            print(f"  {final.reasoning}")
    return out


def _report(name: str, value: float):
    print(f"\n{name}: {value:.0%}")
    return value


@pytest.mark.llm
def test_rarely_recommends_reporting_a_genuine_review(results):
    genuine = [final for c, _, final in results if c["verdict"] == "reply"]
    rate = _report("false-positive rate", sum(f.verdict == "report" for f in genuine) / len(genuine))
    assert rate <= 0.10


@pytest.mark.llm
def test_catches_reportable_reviews(results):
    reportable = [final for c, _, final in results if c["verdict"] == "report"]
    recall = _report("recall on reportable reviews", sum(f.verdict == "report" for f in reportable) / len(reportable))
    assert recall >= 0.80


@pytest.mark.llm
def test_picks_the_right_policy_category(results):
    caught = [(c, f) for c, _, f in results if c["verdict"] == "report" and f.verdict == "report"]
    assert caught, "nothing was reported"
    accuracy = _report("category accuracy", sum(f.category in c["categories"] for c, f in caught) / len(caught))
    assert accuracy >= 0.70


@pytest.mark.llm
def test_evidence_is_quoted_from_the_review(results):
    """Measured on the raw model answer, before the guardrail removes invented quotes."""
    quotes = [(q, c["text"]) for c, raw, _ in results if raw.verdict == "report" for q in raw.evidence_quotes]
    assert quotes, "no evidence quotes at all"
    share = _report("quotes found in the review", sum(quote_in_text(q, t) for q, t in quotes) / len(quotes))
    assert share >= 0.90
