from __future__ import annotations

import os
from typing import Any

from langchain_core.messages import AIMessage

from text_to_sql.config import Settings


class LLMConfigurationError(RuntimeError):
    """Raised when the selected provider has no configured API key."""


def create_chat_model(settings: Settings) -> Any:
    """Create a temperature-zero chat model for the selected provider."""
    if settings.provider == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            raise LLMConfigurationError(
                "OPENAI_API_KEY is missing. Set it in .env, or configure the Groq provider."
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=settings.model, temperature=0, timeout=30, max_retries=0)

    if settings.provider == "groq":
        if not os.getenv("GROQ_API_KEY"):
            raise LLMConfigurationError(
                "GROQ_API_KEY is missing. Set it in .env, or configure the OpenAI provider."
            )
        from langchain_groq import ChatGroq

        return ChatGroq(model=settings.model, temperature=0, timeout=30, max_retries=0)

    raise ValueError("LLM_PROVIDER must be either 'openai' or 'groq'.")


def message_text(message: AIMessage | Any) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        pieces = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "\n".join(piece for piece in pieces if piece).strip()
    return str(content).strip()

