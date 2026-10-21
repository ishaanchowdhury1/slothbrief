"""Local Ollama client with structured output validation."""

import json
import os
import time
from typing import Any

import requests
from pydantic import BaseModel, Field, ValidationError


OLLAMA_URL = os.environ.get("SLOTHBRIEF_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("SLOTHBRIEF_MODEL", "gemma3:4b")
REQUEST_TIMEOUT = 180


class SummaryResult(BaseModel):
    summary: str = Field(min_length=1)
    important_points: list[str] = Field(default_factory=list)


class ActionItem(BaseModel):
    category: str = "action"
    tags: list[str] = Field(default_factory=list)
    task: str = Field(min_length=1)
    owner: str | None = None
    deadline: str | None = None
    amount: str | None = None
    evidence: str = Field(min_length=1)


class ActionItemsResult(BaseModel):
    needs_you: list[ActionItem] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    unsupported_items_dropped: int = 0


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON, tolerating a surrounding Markdown code fence."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()

    value = json.loads(cleaned)
    if not isinstance(value, dict):
        raise ValueError("Ollama response must be a JSON object")
    return value


def ollama_json(prompt: str, *, retries: int = 2) -> dict[str, Any]:
    """Ask Ollama for JSON; retry malformed or invalid responses."""
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        try:
            response = requests.post(
                f"{OLLAMA_URL.rstrip('/')}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                },
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["message"]["content"]
            return _extract_json(content)
        except (
            requests.RequestException,
            KeyError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))

    raise RuntimeError(f"Local Ollama request failed after {retries + 1} attempts: {last_error}")


def validated_summary(prompt: str) -> SummaryResult:
    """Return validated summary structure, retrying once with schema guidance."""
    try:
        return SummaryResult.model_validate(ollama_json(prompt))
    except (ValidationError, RuntimeError) as first_error:
        repair_prompt = (
            f"{prompt}\n\nYour previous response was invalid. Return ONLY a JSON object "
            'with keys "summary" (non-empty string) and "important_points" (array of strings).'
        )
        try:
            return SummaryResult.model_validate(ollama_json(repair_prompt, retries=1))
        except (ValidationError, RuntimeError) as second_error:
            raise RuntimeError(
                f"Could not obtain a valid summary. First error: {first_error}; "
                f"retry error: {second_error}"
            ) from second_error


def validated_actions(prompt: str) -> ActionItemsResult:
    """Return validated action items, retrying once with schema guidance."""
    try:
        return ActionItemsResult.model_validate(ollama_json(prompt))
    except (ValidationError, RuntimeError) as first_error:
        repair_prompt = (
            f"{prompt}\n\nYour previous response was invalid. Return ONLY a JSON object "
            'with key "action_items", an array of objects with "task", "owner", '
            '"deadline", and "evidence". Use null for unknown owner/deadline.'
        )
        try:
            return ActionItemsResult.model_validate(ollama_json(repair_prompt, retries=1))
        except (ValidationError, RuntimeError) as second_error:
            raise RuntimeError(
                f"Could not obtain valid action items. First error: {first_error}; "
                f"retry error: {second_error}"
            ) from second_error
