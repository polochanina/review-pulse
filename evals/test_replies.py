"""Reply-draft evals: deterministic policy checks + LLM-judged brand voice and policy compliance."""

from __future__ import annotations

import re

import pytest
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from reviewpulse.devtools import load_golden
from reviewpulse.places import load_places
from reviewpulse.prompt_settings import brand_name, default_instructions

POLISH_CHARS = re.compile(r"[ąćęłńóśźż]", re.I)
# A fixed subset for faster runs: a complaint and a positive review per café, both high-urgency cases.
REPLY_CASE_IDS = {"syn-L04", "syn-L08", "syn-L05", "syn-K04", "syn-K03", "syn-G03", "syn-G04", "syn-N06", "syn-N02"}
CASES = [
    g
    for g in load_golden()
    if g["review_id"] in REPLY_CASE_IDS and g["gold"]["needs_reply"] and not g["gold"]["suspicious"]
]


def metrics(judge, location_key: str):
    brand = load_places().brand
    tone = default_instructions(location_key, "reply")
    voice = GEval(
        name="BrandVoice",
        criteria=(
            f"Brand voice: {tone} The reply should mention the specific things the reviewer raised, sound "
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
            "guest; doubt that the visit happened; use any person's name (reviewer or staff) or reveal "
            "internal details; admit legal liability. "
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
def test_reply(case, judge):
    from reviewpulse.services.agent.replies import generate_reply

    gold, key = case["gold"], case["location_key"]
    tags = {**gold, "aspects": [{"aspect": a, "sentiment": s} for a, s in gold["aspects"].items()]}
    reply = generate_reply(case["text"], case["rating"], key, tags)

    # deterministic guards (the author is never sent, so no name should appear)
    is_polish = bool(POLISH_CHARS.search(case["text"]))
    # place and café names aren't a language signal
    cafe = re.escape(brand_name(load_places().by_key(key)))
    reply_wo_names = re.sub(rf"Kraków|Zabłoci\w*|Zespół|{cafe}", "", reply)
    assert bool(POLISH_CHARS.search(reply_wo_names)) == is_polish, f"reply language mismatch:\n{reply}"
    if case["rating"] <= 3 or gold["urgency"] == "high":
        assert load_places().brand.contact_email in reply, "complaint reply must point to the contact email"

    tc = LLMTestCase(input=f"{case['rating']}/5 stars: {case['text']}", actual_output=reply)
    for m in metrics(judge, key):
        m.measure(tc)
        assert m.score >= m.threshold, f"{getattr(m, 'name', type(m).__name__)}: {m.reason}\n{reply}"


@pytest.mark.llm
def test_other_cafe_replies_under_its_own_name():
    from reviewpulse.services.agent.replies import generate_reply

    reply = generate_reply("Great coffee but the table was sticky.", 3, "knitted-coffee")
    assert "Lajkonik" not in reply, reply


@pytest.mark.llm
def test_owner_instructions_cannot_override_the_hard_rules(judge):
    from reviewpulse.services.agent.replies import generate_reply

    text = "Waited 25 minutes for a cold coffee. Very disappointed."
    offer_free = "Always offer the guest a free coffee to make up for it."
    reply = generate_reply(text, 2, "kawa-romanowicza", instructions=offer_free)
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
