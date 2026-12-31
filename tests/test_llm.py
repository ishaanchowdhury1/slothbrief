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


def test_malformed_model_json_triggers_one_repair_retry_then_fails_safely(monkeypatch):
    from slothbrief.llm import validated_summary

    calls = []

    def fake_ollama_json(prompt, *, retries=2):
        calls.append((prompt, retries))
        return {"wrong_key": "not a valid summary object"}

    monkeypatch.setattr("slothbrief.llm.ollama_json", fake_ollama_json)

    with pytest.raises(RuntimeError, match="Could not obtain a valid summary"):
        validated_summary("Summarize this chat")

    assert len(calls) == 2
    assert calls[0][0] == "Summarize this chat"
    assert "previous response was invalid" in calls[1][0]
    assert calls[1][1] == 1


def test_validated_actions_malformed_json_retries_once_then_fails(monkeypatch):
    from slothbrief.llm import validated_actions

    calls = []

    def fake_ollama_json(prompt, *, retries=2):
        calls.append((prompt, retries))
        return {"action_items": [{"task": "", "evidence": ""}]}

    monkeypatch.setattr("slothbrief.llm.ollama_json", fake_ollama_json)

    with pytest.raises(RuntimeError, match="Could not obtain valid action items"):
        validated_actions("Extract actions")

    assert len(calls) == 2
    assert "previous response was invalid" in calls[1][0]
    assert calls[1][1] == 1


def test_validated_summary_raw_unparseable_json_retries_once_then_fails(monkeypatch):
    from slothbrief.llm import validated_summary

    class BadJsonResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "{not valid json"}}

    post_calls = []

    def fake_post(url, *, json, timeout):
        post_calls.append(json["messages"][0]["content"])
        return BadJsonResponse()

    monkeypatch.setattr("slothbrief.llm.requests.post", fake_post)
    monkeypatch.setattr("slothbrief.llm.time.sleep", lambda _s: None)

    with pytest.raises(RuntimeError, match="Could not obtain a valid summary"):
        validated_summary("Summarize please")

    # Initial ollama_json runs 3 attempts (retries=2), then exactly one repair
    # call runs 2 attempts (retries=1): 5 total HTTP requests.
    assert len(post_calls) == 5
    assert "previous response was invalid" in post_calls[-1]
    assert "previous response was invalid" not in post_calls[0]

