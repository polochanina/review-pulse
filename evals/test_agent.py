"""Agent evals: trajectory (right tools), deterministic facts, and LLM-judged groundedness."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from deepeval.metrics import GEval, ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from reviewpulse.llm import text_of

CASES = yaml.safe_load((Path(__file__).parent / "data" / "agent_cases.yaml").read_text("utf-8"))


def run_agent(question: str) -> tuple[str, list[ToolCall], list[str]]:
    from reviewpulse.services.agent.graph import build_agent

    agent = build_agent(checkpointer=MemorySaver())
    res = agent.invoke(
        {"messages": [HumanMessage(question)]},
        config={"configurable": {"thread_id": "eval"}, "recursion_limit": 24},
    )
    msgs = res["messages"]
    calls = [
        ToolCall(name=tc["name"], input_parameters=tc["args"])
        for m in msgs
        if isinstance(m, AIMessage)
        for tc in m.tool_calls
    ]
    outputs = [str(m.content) for m in msgs if isinstance(m, ToolMessage)]
    return text_of(msgs[-1]), calls, outputs


@pytest.mark.llm
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_agent_case(case, eval_db, judge):
    answer, calls, tool_outputs = run_agent(case["input"])
    tc = LLMTestCase(
        input=case["input"],
        actual_output=answer,
        tools_called=calls,
        expected_tools=[ToolCall(name=n) for n in case["expected_tools"]],
        retrieval_context=tool_outputs or ["(no tools were called)"],
    )

    # 1) deterministic factual check
    assert any(s.lower() in answer.lower() for s in case["must_mention_any"]), (
        f"answer misses all of {case['must_mention_any']}:\n{answer}"
    )

    # 2) trajectory: expected tools were called (subset match, order-insensitive)
    if case["expected_tools"]:
        tool_metric = ToolCorrectnessMetric(threshold=0.99, model=judge, async_mode=False)
        tool_metric.measure(tc)
        assert tool_metric.score >= tool_metric.threshold, (
            f"called {[c.name for c in calls]}, expected {case['expected_tools']}"
        )
    else:
        assert not calls, f"out-of-scope question should not call tools, called {[c.name for c in calls]}"

    # 3) groundedness: every factual claim/number is supported by tool outputs
    grounded = GEval(
        name="Groundedness",
        criteria=(
            "Every number, date, location and factual claim about reviews in the actual output must be supported "
            "by the retrieval context (the tool outputs). Penalise any invented statistic or quote. "
            "Saying the data is insufficient is acceptable."
        ),
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.RETRIEVAL_CONTEXT],
        model=judge,
        threshold=0.7,
        async_mode=False,
    )
    grounded.measure(tc)
    assert grounded.score >= grounded.threshold, grounded.reason
