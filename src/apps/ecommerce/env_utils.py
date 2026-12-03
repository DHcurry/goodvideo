"""Helpers for validating whether cloud API keys in environment variables are real (non-placeholder)."""

from __future__ import annotations

import os
from typing import Optional

_PLACEHOLDER_MARKERS = (
    "your_",
    "_here",
    "placeholder",
    "changeme",
    "replace_me",
    "example",
    "sk-xxx",
    "muk-your",
)


def is_real_api_key(value: Optional[str]) -> bool:
    """Return True only if value looks like a genuine configured API key (not .env.example template text)."""
    if not value:
        return False
    cleaned = value.strip()
    if len(cleaned) < 6:
        return False
    lower = cleaned.lower()
    if any(marker in lower for marker in _PLACEHOLDER_MARKERS):
        return False
    return True


def has_env_key(env_name: str) -> bool:
    return is_real_api_key(os.getenv(env_name))


def has_llm_key() -> bool:
    provider = os.getenv("LLM_PROVIDER", "dashscope").strip().lower()
    if provider == "openai":
        return has_env_key("OPENAI_API_KEY")
    if provider == "minimax":
        return has_env_key("MINIMAX_API_KEY")
    return has_env_key("DASHSCOPE_API_KEY") or has_env_key("MINIMAX_API_KEY")
