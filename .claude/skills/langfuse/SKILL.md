---
name: langfuse
description: Use when instrumenting LLM calls with Langfuse for tracing/observability — injecting a Langfuse tracer as a dependency, @observe decorators, native Anthropic instrumentation, tying traces to session/user ids, and failing open when tracing breaks.
---

# Langfuse Observability Patterns

Conventions for instrumenting LLM calls with Langfuse in this style.
Follow these when adding tracing/observability to `ClientLLM` or any other
class that talks to an LLM.

---

## Setup

```bash
pip install langfuse
```

Add keys to `.env` and read them through `secrets_utils.py`, the same way
`ANTHROPIC_KEY` is read — never call `os.getenv` from inside a service class.

```python
# utils/secrets_utils.py
def get_secrets():
    secrets = {
        "ANTHROPIC_KEY": os.getenv("ANTHROPIC_KEY").strip('"'),
        "LANGFUSE_PUBLIC_KEY": os.getenv("LANGFUSE_PUBLIC_KEY"),
        "LANGFUSE_SECRET_KEY": os.getenv("LANGFUSE_SECRET_KEY"),
        "LANGFUSE_HOST": os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
    }
    return secrets
```

---

## The tracer is a dependency, not something the client fetches

Following the project's DIP convention, `ClientLLM` receives a configured
`Langfuse` instance through `__init__` — it does not construct its own.

```python
# correct
class ClientLLM:
    def __init__(self, model: str, api_key: str, tracer: Langfuse):
        self.client = Anthropic(api_key=api_key)
        self.model_version = model
        self.tracer = tracer
        self.prompts = get_prompts()

# wrong — class reaches into the environment itself
class ClientLLM:
    def __init__(self, model: str, api_key: str):
        self.tracer = Langfuse(public_key=os.getenv("LANGFUSE_PUBLIC_KEY"), ...)
```

Build the `Langfuse` instance once in `main.py` (or wherever `ClientLLM` is
constructed) from the `secrets` dict, alongside the `Anthropic` client.

---

## Wrap calls with `@observe`, name them after what they do

Decorate the public methods that make an LLM call — `validate_instruction`,
`adjust_text` — not the low-level `response` helper. The trace name should
describe the user-facing operation, matching the `display_*` / `_handle_*`
naming spirit used in the UI layer.

```python
from langfuse import observe


class ClientLLM:
    @observe(name="validate_instruction")
    def validate_instruction(self, instruction: str) -> Tuple[bool, str]: ...

    @observe(name="adjust_text")
    def adjust_text(self, text: str, instruction: str) -> str: ...
```

---

## Use the native Anthropic instrumentation, don't hand-roll spans

Langfuse ships an Anthropic wrapper that captures model, tokens, latency and
cost automatically. Prefer it over manually building `generation` spans
around `self.client.messages.create`.

```python
# correct
from langfuse.anthropic import Anthropic


class ClientLLM:
    def __init__(self, model: str, api_key: str):
        self.client = Anthropic(api_key=api_key)  # langfuse-wrapped client
        ...


# wrong — manually duplicating what the integration already provides
generation = self.tracer.generation(name="adjust_text", model=self.model_version)
response = self.client.messages.create(...)
generation.end(output=response.content[0].text)
```

---

## Tie traces to the Streamlit session, not to a random id

Langfuse traces should carry `session_id` and, if available, `user_id` so
that a full user journey (validation → adjustment → re-runs) groups together
in the dashboard. Read these from `st.session_state` — the single source of
truth for mutable state — and pass them down into the `ClientLLM` calls
rather than generating a new id per request.

```python
# correct — reuse the id already stored in session
self.session.setdefault("trace_session_id", str(uuid.uuid4()))
result = self.llm.adjust_text(text, instruction, session_id=self.session["trace_session_id"])

# wrong — a fresh id every rerun, fragmenting the trace
result = self.llm.adjust_text(text, instruction, session_id=str(uuid.uuid4()))
```

`ClientLLM` methods accept `session_id` (and `user_id`) as plain parameters
and forward them to `langfuse_context.update_current_trace(...)` — they do
not reach into `st.session_state` themselves (UI concerns stay in the UI
class).

---

## Don't let tracing break the app

Tracing is observability, not a system boundary the user depends on. If
Langfuse is unreachable, the app must still answer the user. Catch failures
where the trace is flushed/finalised — typically in `run()` — the same way
unexpected exceptions are caught there, and never let a tracing error mask
or replace the LLM result.

```python
# correct — tracing failure is swallowed, the user still gets their answer
def run(self):
    try:
        self.display_header()
        self.display_main()
    except Exception as e:
        self.show_error(e)
    finally:
        try:
            self.tracer.flush()
        except Exception:
            pass
```

---

## No hardcoded strings, no secrets in code

Trace/observation names are short identifiers, not user-facing copy, so they
stay as plain string literals at the call site (`@observe(name="adjust_text")`)
— they do not belong in `ui_text_en_nl.py`. Public/secret keys and the host
URL always come from `secrets_utils.get_secrets()`, never hardcoded or
committed.

---

## YAGNI

Do not add the following unless a specific, present need exists:
- Custom scoring / evaluation pipelines (add only when there is a defined
  quality metric to track)
- Prompt management via Langfuse (this project already manages prompts in
  `utils/prompts.py` — don't duplicate that source of truth)
- Self-hosted Langfuse (use Langfuse Cloud via `LANGFUSE_HOST` until there is
  a concrete reason — compliance, volume — to self-host)
