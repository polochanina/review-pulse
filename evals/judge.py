"""deepeval judge backed by Claude (deepeval defaults to OpenAI).

The judge is a different, stronger model than the systems under test (default Opus 5.5 judging Haiku/Sonnet
outputs) to limit self-preference bias. Override with JUDGE_MODEL.
"""

from __future__ import annotations

import json
import os
import re

from deepeval.models import DeepEvalBaseLLM
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from reviewpulse.llm import chat_model, structured, text_of


class ClaudeJudge(DeepEvalBaseLLM):
    def __init__(self, model: str | None = None):
        self.model_name = model or os.getenv("JUDGE_MODEL", "claude-opus-5-5")
        super().__init__(self.model_name)

    def load_model(self):
        return chat_model("smart", self.model_name, max_tokens=4096)

    def generate(self, prompt: str, schema: type[BaseModel] | None = None):
        if schema is None:
            return text_of(self.model.invoke([HumanMessage(prompt)]))
        try:
            out = structured(schema, role="smart", model=self.model_name).invoke([HumanMessage(prompt)])
            if out.get("parsed") is not None:
                return out["parsed"]
        except Exception:  # schema not expressible as strict JSON schema -> fall back to text + parse
            pass
        text = text_of(self.model.invoke([HumanMessage(prompt + "\n\nReturn ONLY valid JSON.")]))
        match = re.search(r"\{.*\}", text, re.S)
        return schema.model_validate(json.loads(match.group(0) if match else text))

    async def a_generate(self, prompt: str, schema: type[BaseModel] | None = None):
        return self.generate(prompt, schema)

    def get_model_name(self) -> str:
        return self.model_name
