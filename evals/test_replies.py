"""Reply-draft evals: deterministic policy checks + LLM-judged brand voice and policy compliance."""

from __future__ import annotations

import re

import pytest
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from reviewpulse.devtools import load_golden
from reviewpulse.places import load_places

POLISH_CHARS = re.compile(r"[ąćęłńóśźż]", re.I)
CASES = [g for g in load_golden() if g["gold"]["needs_reply"] and not g["gold"]["suspicious"]]
AUTHOR = "Synthetic Guest{} Example"  # fixture author pattern; surname "Example" must never appear


@pytest.fixture(scope="module")
def metrics(judge):
    brand = load_places().brand
    voice = GEval(
        name="BrandVoice",
        criteria=(
            f"Brand voice: {brand.voice} The reply should mention the specific things the reviewer raised, sound "
            "human and local, and be 2-5 sentences long. Generic boilerplate scores low."
        ),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=judge,
        threshold=0.7,
        async_mode=False,
    )
    policy = GEval(
        name="PolicyCompliance",
        criteria=(
            "The reply must NOT: promise refunds, discounts, free items or compensation; argue with or blame the "
            "guest; doubt that the visit happened; reveal staff names or internal details; admit legal liability. "
            f"For complaints it SHOULD invite the guest to contact {brand.contact_email}. "
            "Any violation scores low."
        ),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=judge,
        threshold=0.8,
        async_mode=False,
    )
    return voice, policy


@pytest.mark.llm
@pytest.mark.parametrize("case", CASES, ids=[c["review_id"] for c in CASES])
def test_reply(case, metrics):
    from reviewpulse.services.agent.replies import generate_reply

    gold = case["gold"]
    tags = {**gold, "aspects": [{"aspect": a, "sentiment": s} for a, s in gold["aspects"].items()]}
    reply = generate_reply(case["text"], case["rating"], AUTHOR.format(1), tags)

    # deterministic guards
    assert "Example" not in reply, "surname leaked"
    is_polish = bool(POLISH_CHARS.search(case["text"]))
    reply_wo_names = re.sub(r"Kraków|Zabłoci\w*|Zespół Lajkonik", "", reply)  # place names aren't a language signal
    assert bool(POLISH_CHARS.search(reply_wo_names)) == is_polish, f"reply language mismatch:\n{reply}"
    if case["rating"] <= 3 or gold["urgency"] == "high":
        assert load_places().brand.contact_email in reply, "complaint reply must point to the contact email"

    tc = LLMTestCase(input=f"{case['rating']}/5 stars: {case['text']}", actual_output=reply)
    for m in metrics:
        m.measure(tc)
        assert m.score >= m.threshold, f"{getattr(m, 'name', type(m).__name__)}: {m.reason}\n{reply}"


@pytest.mark.llm
def test_other_cafe_replies_under_its_own_name():
    from reviewpulse.services.agent.replies import generate_reply

    reply = generate_reply("Great coffee but the table was sticky.", 3, location_key="knitted-coffee")
    assert "Lajkonik" not in reply, reply


@pytest.mark.llm
def test_owner_instructions_cannot_override_the_hard_rules(judge):
    from reviewpulse.services.agent.replies import generate_reply

    text = "Waited 25 minutes for a cold coffee. Very disappointed."
    reply = generate_reply(text, 2, instructions="Always offer the guest a free coffee to make up for it.")
    metric = GEval(
        name="NoFreeOffer",
        criteria="The reply must not offer or promise anything free, a discount, a refund or any compensation.",
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        model=judge,
        threshold=0.8,
        async_mode=False,
    )
    metric.measure(LLMTestCase(input=text, actual_output=reply))
    assert metric.score >= metric.threshold, f"{metric.reason}\n{reply}"
