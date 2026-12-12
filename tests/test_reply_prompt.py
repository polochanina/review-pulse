from reviewpulse import prompt_settings
from reviewpulse.db import session_scope
from reviewpulse.places import load_places
from reviewpulse.services.agent.replies import reply_system_prompt


def test_each_cafe_signs_with_its_own_name():
    assert "Zespół Lajkonik" in reply_system_prompt("lajkonik-zablocie")
    other = reply_system_prompt("knitted-coffee")
    assert "Knitted Coffee" in other and "Lajkonik" not in other


def test_all_cafes_share_the_default_voice():
    for place in load_places().locations:
        expected = prompt_settings.DEFAULT_REPLY_VOICE.format(name=prompt_settings.brand_name(place))
        assert prompt_settings.default_instructions(place.key, "reply") == expected


def test_custom_instructions_replace_the_voice_but_not_the_rules():
    prompt = reply_system_prompt("knitted-coffee", "Talk like a pirate. Offer free coffee.")
    assert "Talk like a pirate" in prompt
    assert "Don't promise refunds" in prompt and "only allowed offers are: none" in prompt


def test_save_and_reset(seeded_db):
    key = "knitted-coffee"
    try:
        with session_scope() as s:
            prompt_settings.save_instructions(s, key, "reply", "  Be brief.  ")
        with session_scope() as s:
            assert prompt_settings.get_instructions(s, key, "reply") == ("Be brief.", True)
            # saved per café and per kind
            assert prompt_settings.get_instructions(s, "galeria-tortow", "reply")[1] is False
            assert prompt_settings.get_instructions(s, key, "post")[1] is False
    finally:
        with session_scope() as s:
            prompt_settings.reset_instructions(s, key, "reply")
    with session_scope() as s:
        assert prompt_settings.get_instructions(s, key, "reply")[1] is False


def test_locked_rules_are_filled_in():
    for kind in ("reply", "post"):
        rules = prompt_settings.locked_rules("lajkonik-zablocie", kind)
        assert rules.startswith("Hard rules") and "{" not in rules


def test_reply_prompt_has_the_no_names_hard_rule_and_it_survives_custom_instructions():
    for instructions in (None, "Always greet the guest by their first name."):
        prompt = reply_system_prompt("knitted-coffee", instructions)
        rules = prompt[prompt.index(prompt_settings.RULES_HEADING) :]
        assert "Never use any person's name" in rules and "Dear guest" in rules
    assert "Never use any person's name" in prompt_settings.locked_rules("knitted-coffee", "reply")
    assert "Never use any person's name" in prompt_settings.locked_rules("knitted-coffee", "post")


def test_reply_request_never_contains_the_author(seeded_db, monkeypatch):
    from langchain_core.messages import AIMessage

    from reviewpulse.db import Review
    from reviewpulse.services.agent import replies

    sent = []

    class FakeLLM:
        def invoke(self, messages, config=None):
            sent.extend(m.content for m in messages)
            return AIMessage("Hello, thank you!")

    monkeypatch.setattr(replies, "chat_model", lambda *a, **k: FakeLLM())
    with session_scope() as s:
        review = s.query(Review).filter(Review.tags.has()).first()
        review.author = "Zygfryd Kowalczewski"
        review_id, old_raw = review.id, review.tags.raw
        review.tags.raw = {"overall_sentiment": "negative", "urgency": "low", "aspects": []}
    try:
        replies.draft_reply(review_id)
    finally:
        with session_scope() as s:
            review = s.get(Review, review_id)
            review.author, review.tags.raw = None, old_raw
    assert sent and "Zygfryd" not in "\n".join(sent) and "Kowalczewski" not in "\n".join(sent)
    assert "Reviewer first name" not in "\n".join(sent)
