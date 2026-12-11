"""Optional Langfuse tracing. Enabled only when LANGFUSE_PUBLIC_KEY/SECRET_KEY are set, so nothing breaks without it."""

from __future__ import annotations

import os


def run_config(name: str, **metadata) -> dict:
    """RunnableConfig with tracing (if configured) + a readable run name and metadata (shown in Langfuse)."""
    callbacks = []
    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        from langfuse.langchain import CallbackHandler

        callbacks.append(CallbackHandler())
    return {"callbacks": callbacks, "run_name": name, "metadata": metadata}
