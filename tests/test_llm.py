import json

import pytest
from pydantic import ValidationError

from slothbrief.llm import (
    ActionItemsResult,
    SummaryResult,
    _extract_json,
    ollama_json,
)


def test_extract_plain_json():
    assert _extract_json('{"summary":"hello"}') == {"summary": "hello"}


def test_extract_json_code_fence():
    assert _extract_json('```json\n{"summary":"hello"}\n```') == {
        "summary": "hello"
    }


def test_extract_json_rejects_array():
    with pytest.raises(ValueError):
        _extract_json('["not", "an", "object"]')


def test_summary_schema_requires_nonempty_summary():
    with pytest.raises(ValidationError):
        SummaryResult.model_validate({"summary": ""})


def test_action_item_schema_accepts_unknown_owner_deadline():
    result = ActionItemsResult.model_validate(
        {
            "action_items": [
                {
                    "task": "Submit the form",
                    "owner": None,
                    "deadline": None,
                    "evidence": "Please submit the form.",
                }
            ]
        }
    )
    assert result.action_items[0].owner is None


def test_ollama_json_posts_expected_payload(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": '{"summary":"ok"}'}}

    captured = {}

    def fake_post(url, *, json, timeout):
        captured.update(url=url, payload=json, timeout=timeout)
        return FakeResponse()

    monkeypatch.setattr("slothbrief.llm.requests.post", fake_post)
    result = ollama_json("test prompt", retries=0)

    assert result == {"summary": "ok"}
    assert captured["url"].endswith("/api/chat")
    assert captured["payload"]["format"] == "json"
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["messages"][0]["content"] == "test prompt"
