---
name: python
description: Use when writing or reviewing general Python code in this style — encapsulating behavior in classes, SOLID/DRY/KISS/YAGNI, file/folder structure, method visibility, type hints, and error handling at system boundaries only.
---

# Python Code Patterns

Conventions for writing Python code in any project in this style.
Follow these when generating or modifying Python code.

---

## Encapsulation: behavior lives in classes

Every logical unit of behavior is a class. Only two things live at module level:
- **Pure constants** (dicts, strings, numbers)
- **The entry-point function** (the one thing that wires everything together)

Dependencies are injected via `__init__`, not fetched inside methods.

```python
# correct
class ApiClient:
    def __init__(self, model: str, api_key: str):
        self.client = SomeSDK(api_key=api_key)
        self.model = model


# wrong — fetches its own dependencies
class ApiClient:
    def __init__(self):
        self.api_key = os.getenv("API_KEY")
```

---

## File and folder structure

```
main.py / app.py       # Entry point only — wires things together, no logic
utils/
  config.py            # App-level constants
  secrets_utils.py     # Reads env vars, returns a dict
  <domain>.py          # One class per file, one responsibility per file
```

**One responsibility per file.** If a file grows two unrelated concerns, split it.
New utilities go in `utils/`. New entry points go at the project root.

---

## SOLID

### Single Responsibility Principle
Each class answers one question: "what do I do?"

- An API client talks to the API — it does not render UI.
- A UI class renders output — it does not call external services directly.
- A config file holds constants — it does not read from disk or environment.

### Open/Closed Principle
Extend by adding to data structures, not by editing callers.

```python
# correct — add behavior by adding a key; callers are unchanged
def get_prompts() -> dict:
    return {
        "validate": VALIDATE_PROMPT,
        "adjust": ADJUST_PROMPT,
        "summarise": SUMMARISE_PROMPT,  # new, no caller changes needed
    }


# wrong — callers must be updated each time
def get_validate_prompt(): ...
def get_adjust_prompt(): ...
```

### Dependency Inversion Principle
High-level classes receive dependencies; they do not create or fetch them.

```python
# correct — dependencies are passed in
class Processor:
    def __init__(self, client: ApiClient, config: dict): ...


# wrong — Processor decides where to get things
class Processor:
    def __init__(self):
        self.client = ApiClient(api_key=os.getenv("API_KEY"))
        self.config = load_config("config.json")
```

---

## DRY — Don't Repeat Yourself

Extract any logic used more than once into a private method or shared constant.

```python
# correct — one helper, called with different arguments
self._render_counter(count_a, max_a, selector_a)
self._render_counter(count_b, max_b, selector_b)

# wrong — the same block copy-pasted twice
```

All user-visible strings live in a dedicated constants file.
A string that appears in more than one place must be a named constant, never a repeated literal.

---

## KISS — Keep It Simple

- Use plain `dict` for static data — not a class with getters.
- Keep entry-point functions short. Do not add logic to them.
- Do not introduce base classes or inheritance until two concrete classes share significant, non-trivial behavior.

```python
# correct
CONFIG = {"name": "MyApp", "version": "1.0"}


# wrong — unnecessary class for static data
class Config:
    name = "MyApp"
    version = "1.0"
```

---

## YAGNI — You Aren't Gonna Need It

Do not add the following unless a specific, present need exists:

- Logging frameworks (use the framework's native error display instead)
- Retry logic (add only when flakiness is observed and measured)
- Abstract base classes (add only when multiple concrete implementations exist)
- Caching layers (add only when a performance problem is measured)
- Persistence / databases (add only when stateless processing is insufficient)

---

## Method visibility

| Prefix | Meaning |
|--------|---------|
| no prefix | Public API — may be called by code outside the class |
| `_` single underscore | Private helper — called only within the class |

Public methods form the contract. Private methods are implementation detail.

---

## Type hints

All method signatures carry type hints — parameters and return types.

```python
from typing import Tuple, List, Dict, Optional


def validate(self, instruction: str) -> Tuple[bool, str]: ...
def process(self, items: List[Dict[str, str]], max_count: int) -> Optional[str]: ...
```

---

## Error handling

Catch exceptions only at system boundaries — external API calls and entry points.
Do not wrap internal, pure logic in `try/except`.

```python
# correct — catch at the external boundary
def call_api(self, prompt: str) -> str:
    try:
        return self.client.send(prompt)
    except Exception as e:
        return f"Error: {e}"


# wrong — catching inside a pure internal helper
def _build_prompt(self, text: str) -> str:
    try:
        return f"Text: {text}"
    except Exception:
        return ""
```

The top-level `run()` method (or equivalent) should have one outer `try/except`
to surface unexpected errors gracefully rather than crashing silently.
