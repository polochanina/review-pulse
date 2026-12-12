"""Single place that constructs chat models, so provider changes stay in one file.

Notes for current Claude models (Haiku 5.5 / Sonnet 5.5):
- don't pass temperature/top_p (non-default sampling params are rejected);
- forced tool_choice is rejected on Sonnet 5.5, so structured output uses native JSON-schema output
  (`method="json_schema"`) rather than LangChain's default forced-tool trick.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage

from reviewpulse.config import get_settings

Role = Literal["fast", "smart"]

# The calling visitor's own Anthropic key (set per request by the API middleware, never stored).
# Without one, the SDK reads ANTHROPIC_API_KEY from the environment, as in local runs.
user_api_key: ContextVar[str | None] = ContextVar("user_api_key", default=None)


def model_id(role: Role, override: str | None = None) -> str:
    s = get_settings()
    return override or (s.fast_model if role == "fast" else s.smart_model)


def check_key(key: str) -> None:
    """Raise anthropic.AuthenticationError if the key is rejected. Listing models is free."""
    import anthropic

    anthropic.Anthropic(api_key=key).models.list(limit=1)


def chat_model(
    role: Role = "smart", model: str | None = None, max_tokens: int = 4096, thinking: dict | None = None
) -> BaseChatModel:
    name = model_id(role, model)
    from langchain_anthropic import ChatAnthropic

    key = user_api_key.get()
    extra = {"api_key": key} if key else {}
    return ChatAnthropic(model=name, max_tokens=max_tokens, max_retries=3, thinking=thinking, **extra)


def structured(schema, role: Role = "fast", model: str | None = None):
    """Model that returns a validated Pydantic object (plus the raw message, for token usage)."""
    # json_schema = native structured output on the Anthropic API
    return chat_model(role, model).with_structured_output(schema, method="json_schema", include_raw=True)


def text_of(message: BaseMessage) -> str:
    """Extract plain text from a message whose content may be a list of blocks (text/thinking/tool_use)."""
    content = message.content
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts).strip()
