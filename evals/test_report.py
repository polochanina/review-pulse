"""Report evals: deterministic number-grounding check + deepeval faithfulness against the source data."""

from __future__ import annotations

import json

import pytest
from deepeval.metrics import FaithfulnessMetric
from deepeval.test_case import LLMTestCase


@pytest.mark.llm
@pytest.mark.parametrize("location_key,days", [("lajkonik-zablocie", 60), ("knitted-coffee", 90)])
def test_report(location_key, days, eval_db, judge):
    from reviewpulse.services.agent.report import generate_report

    state = generate_report(location_key, days)
    assert not state["unsupported"], f"ungrounded numbers after {state['attempts']} attempts: {state['unsupported']}"
    for heading in ("TL;DR", "What hurts us", "Versus competitors", "Action items"):
        assert heading.lower() in state["draft"].lower(), f"missing section {heading}"

    tc = LLMTestCase(
        input=f"Reputation report for {location_key}, last {days} days",
        actual_output=state["draft"],
        retrieval_context=[json.dumps(state["data"], ensure_ascii=False)],
    )
    m = FaithfulnessMetric(threshold=0.85, model=judge, async_mode=False)
    m.measure(tc)
    assert m.score >= m.threshold, m.reason
