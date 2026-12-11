"""Agent wiring test with a scripted fake model: no LLM call, but real tools, real ToolNode, real DB."""

from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from reviewpulse.services.agent.graph import build_agent, chat


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):  # the fake ignores tool schemas and replays the script
        return self


def test_agent_runs_tools_and_returns_trace(seeded_db):
    script = [
        AIMessage(
            content="",
            tool_calls=[{"id": "c1", "name": "get_location_stats", "args": {"location_key": "lajkonik-zablocie"}}],
        ),
        AIMessage(
            content="",
            tool_calls=[{"id": "c2", "name": "get_location_stats", "args": {"location_key": "nope"}}],
        ),
        AIMessage(content="Rating fell mainly because of queues."),
    ]
    agent = build_agent(checkpointer=MemorySaver(), llm=ScriptedModel(responses=script))
    res = chat("Why did the rating drop?", "t1", agent=agent)

    assert res.answer == "Rating fell mainly because of queues."
    assert [t.name for t in res.tool_calls] == ["get_location_stats", "get_location_stats"]

    state = agent.get_state({"configurable": {"thread_id": "t1"}}).values
    tool_msgs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert json.loads(tool_msgs[0].content)["review_count"] == 12  # default 90 days excludes L12, L13, L15
    # bad location -> error is returned to the model (so it can self-correct), not raised
    assert "Valid keys" in tool_msgs[1].content
