---
name: langgraph
description: Use when building or modifying LangGraph workflows in Python — defining TypedDict state, nodes, conditional edges, compiling graphs, async nodes/ainvoke, and deciding whether a graph is even needed versus a plain LLM call.
---

# LangGraph — Code Patterns & Best Practices

Conventions for building LangGraph workflows in Python. Follow these when generating or modifying graph-based LLM pipelines.

---

## Core concepts

| Concept | What it is |
|---|---|
| `State` | A `TypedDict` — the shared data structure passed between nodes |
| Node | A function `(state: State) -> dict` — returns only the fields it updates |
| Edge | A directed connection between nodes |
| Conditional edge | A function `(state: State) -> str` that returns the name of the next node |
| Graph | A `StateGraph(State)` — compiled once, invoked many times |

---

## State: TypedDict, not dataclass

Define state as a plain `TypedDict`. Fields are the full contract of the graph.

```python
from typing import TypedDict


class PipelineState(TypedDict):
    input_text: str
    instruction: str
    is_valid: bool
    validation_reason: str
    output_text: str
```

**Rules:**
- All fields that any node reads or writes must be declared here.
- Initialise every field before calling `graph.invoke()` — LangGraph does not set defaults.
- Keep state flat. Nested dicts are harder to partially update.

---

## Nodes: functions that return partial state

A node receives the full state and returns a `dict` with only the keys it changed.

```python
def validate_node(state: PipelineState) -> dict:
    result = llm.validate(state["instruction"])
    return {"is_valid": result.valid, "validation_reason": result.reason}


def adjust_node(state: PipelineState) -> dict:
    output = llm.adjust(state["input_text"], state["instruction"])
    return {"output_text": output}
```

**Rules:**
- Nodes must not mutate the incoming state dict — always return a new dict.
- Catch exceptions inside the node; return error signals via state fields so the graph can route around them.
- Keep node functions thin: one LLM call or one tool call per node. Split if a node does two separate things.

---

## Building and compiling the graph

```python
from langgraph.graph import StateGraph, END


def _build_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("validate", validate_node)
    graph.add_node("adjust", adjust_node)

    graph.set_entry_point("validate")

    graph.add_conditional_edges(
        "validate",
        lambda state: "adjust" if state["is_valid"] else END,
    )
    graph.add_edge("adjust", END)

    return graph.compile()
```

**Rules:**
- Compile the graph once (e.g. in `__init__`). The compiled object is thread-safe and reusable.
- `set_entry_point` sets the first node. Every path through the graph must eventually reach `END`.
- Use `add_conditional_edges` for any branching; use `add_edge` for unconditional transitions.

---

## Wrapping the graph in a class

The graph is an implementation detail. Callers use domain methods, not `invoke`.

```python
class ClientLLM:
    def __init__(self, model: str, api_key: str):
        self._llm = ChatAnthropic(model=model, api_key=api_key, temperature=0)
        self._graph = self._build_graph()

    def _build_graph(self): ...  # returns compiled graph
    def _validate_node(self, state): ...
    def _adjust_node(self, state): ...

    def process(self, text: str, instruction: str) -> tuple[bool, str, str]:
        state = self._graph.invoke(
            {
                "input_text": text,
                "instruction": instruction,
                "is_valid": False,
                "validation_reason": "",
                "output_text": "",
            }
        )
        return state["is_valid"], state["validation_reason"], state["output_text"]
```

**Rules:**
- Follow the project's DIP convention: the graph is built in `__init__`, not fetched.
- Expose the minimal public API needed by callers. `invoke` is internal.
- If a method bypasses the graph (e.g. a standalone LLM call with no branching), implement it directly — don't force it into a graph for the sake of it.

---

## Conditional routing

The routing function receives the full state and returns a node name or `END`.

```python
def _route(state: PipelineState) -> str:
    if not state["is_valid"]:
        return END
    if state["needs_review"]:
        return "review"
    return "adjust"


graph.add_conditional_edges("validate", _route)
```

**Rules:**
- Routing functions must be pure — no side effects, no LLM calls.
- Return `END` (imported from `langgraph.graph`) to terminate; never `"END"` as a string.
- If there are more than three branches, extract the routing function and name it clearly.

---

## LLM calls inside nodes

Use `langchain-anthropic` (or another LangChain provider) so nodes integrate cleanly with LangGraph's tracing and streaming.

```python
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage


class ClientLLM:
    def __init__(self, model: str, api_key: str):
        self._llm = ChatAnthropic(model=model, api_key=api_key, temperature=0)

    def _call(self, system_prompt: str, user_prompt: str, max_tokens: int = 1000) -> str:
        llm = self._llm.bind(max_tokens=max_tokens)
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        return llm.invoke(messages).content
```

**Rules:**
- Bind per-call parameters (e.g. `max_tokens`) with `.bind()` rather than constructing a new client each time.
- The base `_llm` instance is shared; `.bind()` returns a lightweight wrapper — it is safe to call from multiple nodes.

---

## JSON parsing helper

Nodes that parse LLM JSON output share one private helper.

```python
def _parse_json(self, raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(cleaned)
```

**Rules:**
- One helper per class, not one per node.
- Let `json.loads` raise — catch at the node boundary and translate to a state error field.

---

## Error handling

Errors surface as state fields, not exceptions propagating out of nodes.

```python
def _validate_node(self, state: PipelineState) -> dict:
    try:
        raw = self._call(self._prompts["VALIDATION_PROMPT"], prompt, max_tokens=300)
        result = self._parse_json(raw)
        return {"is_valid": result.get("valid", False), "validation_reason": result.get("reason", "")}
    except Exception as e:
        return {"is_valid": False, "validation_reason": f"Validation failed: {e}"}
```

**Rules:**
- Catch at the node boundary, not inside `_call` or `_parse_json`.
- The routing function reads the error-signal field and routes to `END` or an error node.
- Let the public method (`process`, `adjust_text`) propagate or surface errors to callers after `invoke` returns.

---

## Async nodes and ainvoke

When the graph runs inside an `async` context (e.g. a FastAPI route), make nodes `async def` and call `graph.ainvoke()`. This enables true non-blocking I/O via the LangChain provider's native async client — no thread pool overhead.

```python
async def _acall(self, system_prompt: str, user_prompt: str, max_tokens: int = 1000) -> str:
    llm = self._llm.bind(max_tokens=max_tokens)
    messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
    return (await llm.ainvoke(messages)).content


async def _validate_node(self, state: PipelineState) -> dict:
    raw = await self._acall(self._prompts["VALIDATION_PROMPT"], prompt, max_tokens=300)
    ...


async def aprocess(self, text: str, instruction: str) -> tuple:
    state = await self._graph.ainvoke(initial_state)
    return state["is_valid"], state["validation_reason"], state["output_text"]
```

**Rules:**
- Async nodes require `ainvoke()`. Calling `invoke()` on a graph with async nodes raises a runtime error.
- Sync callers (Streamlit, eval pipelines) use `asyncio.run(self.aprocess(...))` — safe when there is no running event loop on the calling thread.
- Do not mix async nodes and sync nodes in the same graph. Pick one mode per graph.
- Keep `judge_output`, `validate_meaning`, and other single-call eval methods sync — they are called from batch pipelines where concurrency is not needed.

---

## When NOT to use a graph

A `StateGraph` adds overhead — use it only when at least one of these is true:

- There is **branching** based on LLM output (e.g. validate → route → adjust or skip).
- There are **three or more sequential LLM steps** where each step's output feeds the next.
- You need **LangGraph's built-in tracing, streaming, or checkpointing**.

For a single LLM call with no branching, use `self._call(...)` directly. Don't wrap it in a one-node graph.

---

## YAGNI

Do not add the following unless a specific, present need exists:

- **Checkpointing / persistence** (`MemorySaver`, `SqliteSaver`) — add only when the graph must resume across restarts or sessions.
- **Streaming** (`graph.stream(...)`) — add only when the UI needs token-by-token output.
- **Parallel nodes** (`Send` API) — add only when two independent LLM calls can run concurrently and latency matters.
- **Human-in-the-loop interrupts** (`interrupt_before`) — add only when a user must approve a step before it runs.
- **Subgraphs** — add only when a nested pipeline is reused in multiple parent graphs.
