from reviewpulse import prompt_settings
from reviewpulse.db import session_scope
from reviewpulse.services.agent.replies import reply_system_prompt


def test_each_cafe_signs_with_its_own_name():
    assert "Zespół Lajkonik" in reply_system_prompt()
    other = reply_system_prompt("knitted-coffee")
    assert "Knitted Coffee" in other and "Lajkonik" not in other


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
