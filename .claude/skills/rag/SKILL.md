---
name: rag
description: Use when adding retrieval-augmented generation (RAG) to an LLM client class — wiring a Retriever as an injected dependency, building prompts from named templates with retrieved context, and degrading gracefully when retrieval fails or returns nothing.
---

# Retrieval-Augmented Generation (RAG) Patterns

Conventions for adding retrieval-augmented generation to an LLM client class
in this style. Follow these when a feature needs the LLM to answer using
project-specific or external documents rather than its own knowledge.

---

## Setup

```bash
pip install chromadb anthropic
```

Add any vector-store keys/paths/URLs to `.env` and read them through whatever
config/secrets module the project already uses for credentials — never call
`os.getenv` from inside a service class.

```python
def get_secrets():
    return {
        "API_KEY": os.getenv("API_KEY").strip('"'),
        "VECTOR_STORE_PATH": os.getenv("VECTOR_STORE_PATH", "./chroma"),
    }
```

---

## Retrieval is a dependency, not something the client fetches

Following the Dependency Inversion Principle, the LLM client receives a
configured retriever through `__init__` — it does not construct or configure
its own vector store.

```python
# correct
class ClientLLM:
    def __init__(self, model: str, api_key: str, retriever: Retriever):
        self.client = Anthropic(api_key=api_key)
        self.model_version = model
        self.retriever = retriever


# wrong — client reaches into the environment and builds its own store
class ClientLLM:
    def __init__(self, model: str, api_key: str):
        self.retriever = chromadb.PersistentClient(path=os.getenv("VECTOR_STORE_PATH"))
```

Build the `Retriever` once at the entry point, alongside the LLM client, and
pass it down — the same place all other dependencies are wired together.

---

## One class, one responsibility: `Retriever` retrieves, the LLM client generates

Put embedding, indexing and similarity search in their own class
(e.g. `retriever.py`). The LLM client only asks for relevant chunks and folds
them into the prompt — it never touches the vector store directly.

```python
class Retriever:
    def __init__(self, store: chromadb.Collection, embedder: Anthropic):
        self.store = store
        self.embedder = embedder

    def get_relevant_chunks(self, query: str, top_k: int = 5) -> List[str]: ...


class ClientLLM:
    def adjust_text(self, text: str, instruction: str) -> str:
        context = self.retriever.get_relevant_chunks(text)
        prompt = self.prompts["adjust_with_context"].format(context=context, text=text)
        ...
```

---

## Build the prompt from a named template, not inline

Retrieved context is just another prompt input. Add a named template
(e.g. `ADJUST_WITH_CONTEXT_PROMPT`) to wherever prompts already live and
register it alongside the others — extend the dict, don't add a new method
per template (Open/Closed Principle).

```python
# correct — context is formatted into an existing, named template
prompt = self.prompts["adjust_with_context"].format(context=context, text=text)

# wrong — building the augmented prompt by string-concatenation at the call site
prompt = "Use this context:\n" + "\n".join(context) + "\n\nText: " + text
```

---

## Degrade gracefully when retrieval fails or returns nothing

Retrieval is an enhancement, not a system boundary the user depends on. If the
vector store is unreachable or returns no matches, fall back to the
non-retrieval prompt rather than failing the whole request.

```python
# correct
def adjust_text(self, text: str, instruction: str) -> str:
    try:
        context = self.retriever.get_relevant_chunks(text)
    except Exception:
        context = []
    prompt_key = "adjust_with_context" if context else "adjust"
    prompt = self.prompts[prompt_key].format(context=context, text=text)
    ...
```

---

## Tie retrieval to the same session/user ids as the rest of the trace

If LLM-call tracing/observability is in place, the retrieval step should carry
the same `session_id` / `user_id` as the generation calls, so a full journey
(retrieve → generate) groups together in the dashboard. Read these ids from
wherever session state already lives, and pass them down — `Retriever` and the
LLM client accept them as plain parameters, they don't fetch them.

---

## No hardcoded strings, no secrets in code

Prompt templates live with the project's other prompts; user-facing copy
(e.g. "No relevant context found") lives with the project's other UI strings.
Vector-store paths, hosts and keys always come from the project's
secrets/config module, never hardcoded.

---

## YAGNI

Do not add the following unless a specific, present need exists:

- A hosted/managed vector database (use a local persistent store like Chroma
  until volume or multi-instance deployment requires otherwise)
- Re-ranking models or hybrid search (add only when plain similarity search is
  measured to return poor results)
- Chunking strategies beyond a simple fixed-size splitter (add only when a
  concrete document type is shown to need it)
- Document ingestion pipelines / schedulers (add only when documents change
  often enough that manual re-indexing is a real burden)
