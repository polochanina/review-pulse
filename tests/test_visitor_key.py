"""Public demo: each request uses its own caller's Anthropic key; shared data is read-only online."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from reviewpulse import llm
from reviewpulse.api import app
from reviewpulse.config import get_settings
from reviewpulse.services.agent import graph


def _key_of(model) -> str:
    return model.anthropic_api_key.get_secret_value()


def test_chat_model_uses_the_callers_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-server")
    token = llm.user_api_key.set("sk-ant-visitor-a")
    try:
        assert _key_of(llm.chat_model("fast")) == "sk-ant-visitor-a"
    finally:
        llm.user_api_key.reset(token)
    assert _key_of(llm.chat_model("fast")) == "sk-ant-server"


def test_agent_is_not_shared_between_callers(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-server")
    assert graph.default_agent() is not graph.default_agent()  # a cached agent would keep the first key
    assert graph._memory() is graph._memory()  # conversations still persist


def test_header_reaches_the_model_for_that_request_only(monkeypatch):
    seen = []

    def spy(role="smart", model=None, max_tokens=4096):
        seen.append(llm.user_api_key.get())
        raise RuntimeError("stop here")

    monkeypatch.setattr(graph, "chat_model", spy)
    client = TestClient(app, raise_server_exceptions=False)
    client.post("/chat", json={"message": "hi"}, headers={"X-Anthropic-Key": "sk-ant-visitor-b"})
    client.post("/chat", json={"message": "hi"})
    assert seen == ["sk-ant-visitor-b", None]


@pytest.fixture
def public_demo(monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("PUBLIC_DEMO")
    get_settings.cache_clear()


def test_public_demo_blocks_writes_to_shared_data(public_demo, seeded_db):
    client = TestClient(app)
    assert client.post("/ingest", json={"source": "file"}).status_code == 403
    assert client.post("/retag").status_code == 403
    assert client.patch("/reviews/any", json={}).status_code == 403
    assert client.get("/locations").status_code == 200
