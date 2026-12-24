"""The assistant: Claude, or simple rules inside the project. AI_PROVIDER chooses."""

from functools import lru_cache

from app.adapters.assistant.base import Assistant, NoAnswer, Passage, Sentence, Usage
from app.adapters.assistant.rules import SimpleRules
from app.core.settings import get_settings


@lru_cache
def get_assistant(name: str = "") -> Assistant:
    if (name or get_settings().ai_provider) == "claude":
        from app.adapters.assistant.claude import Claude

        return Claude()
    return SimpleRules()


__all__ = ["Assistant", "NoAnswer", "Passage", "Sentence", "SimpleRules", "Usage", "get_assistant"]
