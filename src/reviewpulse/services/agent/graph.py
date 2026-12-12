"""Reputation agent: a hand-built LangGraph ReAct loop (model <-> tools) with per-thread memory.

START -> agent --(tool_calls?)--> tools -> agent ... -> END
"""

from __future__ import annotations

import json
from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from reviewpulse import analytics, prompts
from reviewpulse.config import get_settings
from reviewpulse.db import session_scope
from reviewpulse.llm import chat_model, text_of
from reviewpulse.models import Aspect, ChatResponse, Sentiment, ToolCallTrace
from reviewpulse.places import load_places
from reviewpulse.services.agent import replies
from reviewpulse.tracing import run_config


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ tools (thin wrappers over analytics)


@tool
def list_locations() -> str:
    """List all cafés (the owner's and competitors) with review counts and all-time average rating."""
    with session_scope() as s:
        return _json(analytics.list_locations(s))


@tool
def get_location_stats(location_key: str, days: int = 90) -> str:
    """Health snapshot of ONE location for the last `days` days: review count, average rating and change vs the
    previous period of equal length, rating distribution, sentiment shares, per-aspect positive/negative
    mentions, owner reply rate, open reviews needing a reply, suspicious reviews. `own_chain` (null if the café
    is independent) has the current all-time Google rating of this café and of the larger chain it belongs to."""
    with session_scope() as s:
        return _json(analytics.location_stats(s, location_key, days))


@tool
def search_reviews(
    location_key: str | None = None,
    aspect: Aspect | None = None,
    sentiment: Sentiment | None = None,
    days: int | None = None,
    min_rating: int | None = None,
    max_rating: int | None = None,
    text_query: str | None = None,
    needs_reply: bool | None = None,
    limit: int = 8,
) -> str:
    """Find individual reviews (newest first) to quote as evidence. `sentiment` applies to `aspect` when given,
    otherwise to the whole review. `text_query` is a case-insensitive substring (reviews are mostly Polish,
    e.g. 'kolejka' = queue, 'drogo' = expensive). needs_reply=true returns open reviews still awaiting a reply.
    Max 25 results."""
    with session_scope() as s:
        return _json(
            analytics.search_reviews(
                s, location_key, aspect, sentiment, days, min_rating, max_rating, text_query, needs_reply, limit
            )
        )


@tool
def compare_locations(days: int = 90, aspect: Aspect | None = None) -> str:
    """Compare ALL locations side by side for the last `days` days: review count, average rating, and either
    one aspect's mentions/positive/negative share (if `aspect` given) or negative share for every aspect.
    Each row's `google_rating` is the café's all-time Google Maps rating, independent of `days`.
    Each row's `own_chain` has the current rating of that café's larger chain, if it has one."""
    with session_scope() as s:
        return _json(analytics.compare_locations(s, days, aspect))


@tool
def get_rating_trend(location_key: str, months: int = 6, aspect: Aspect | None = None) -> str:
    """Monthly review count and average rating for one location (optionally an aspect's monthly negative share).
    Use to find WHEN something changed."""
    with session_scope() as s:
        return _json(analytics.rating_trend(s, location_key, months, aspect))


@tool
def draft_reply(review_id: str) -> str:
    """Draft a brand-voice reply to one review and save it to the owner's approval inbox. Does NOT publish."""
    row = replies.draft_reply(review_id)
    return _json({"draft_id": row.id, "review_id": review_id, "status": "saved_for_approval", "draft": row.draft})


TOOLS = [list_locations, get_location_stats, search_reviews, compare_locations, get_rating_trend, draft_reply]


# ------------------------------------------------------------------ graph


def system_prompt() -> str:
    places = load_places()
    locs = "\n".join(f"- {p.key}: {p.name}{' (default)' if p.is_target else ''}" for p in places.locations)
    return prompts.load("agent_system").format(
        brand=places.brand.name,
        target_name=places.target.name,
        target_key=places.target.key,
        city=places.brand.city,
        locations=locs,
        today=get_settings().now().date().isoformat(),
    )


def build_agent(model: str | None = None, checkpointer=None, llm=None):
    """`llm` lets tests inject a scripted chat model; by default the configured smart model is used."""
    llm = (llm or chat_model("smart", model)).bind_tools(TOOLS)

    def call_model(state: MessagesState):
        return {"messages": [llm.invoke([SystemMessage(system_prompt()), *state["messages"]])]}

    g = StateGraph(MessagesState)
    g.add_node("agent", call_model)
    g.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


@lru_cache
def _memory() -> MemorySaver:
    return MemorySaver()


def default_agent():
    # Built per call, not cached: the model carries the calling visitor's API key (llm.user_api_key).
    # Only the conversation memory is shared.
    return build_agent(checkpointer=_memory())


def chat(message: str, thread_id: str = "default", agent=None, location_key: str | None = None) -> ChatResponse:
    agent = agent or default_agent()
    if location_key:
        name = next((p.name for p in load_places().locations if p.key == location_key), location_key)
        message = f"[Context: the owner is viewing {name} (location_key: {location_key})]\n{message}"
    config = run_config("agent_chat", thread_id=thread_id) | {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 24,
    }
    result = agent.invoke({"messages": [HumanMessage(message)]}, config=config)
    msgs = result["messages"]
    last_human = max(i for i, m in enumerate(msgs) if isinstance(m, HumanMessage))
    calls = [
        ToolCallTrace(name=tc["name"], args=tc["args"])
        for m in msgs[last_human + 1 :]
        if isinstance(m, AIMessage)
        for tc in m.tool_calls
    ]
    return ChatResponse(answer=text_of(msgs[-1]), thread_id=thread_id, tool_calls=calls)
