"""Tests for demo mode (no Ollama required)."""

import requests

from slothbrief.demo import (
    DEMO_LABEL,
    extract_grounded_demo_actions,
    is_demo_env,
    is_ollama_reachable,
    list_sample_chats,
    load_sample_chats,
    run_demo_pipeline,
    scripted_summarize,
    should_use_demo_mode,
)
from slothbrief.parser import parse_whatsapp_export


def test_is_demo_env(monkeypatch):
    monkeypatch.delenv("SLOTHBRIEF_DEMO", raising=False)
    assert not is_demo_env()

    for val in ("1", "true", "TRUE", "yes", "on"):
        monkeypatch.setenv("SLOTHBRIEF_DEMO", val)
        assert is_demo_env()

    monkeypatch.setenv("SLOTHBRIEF_DEMO", "0")
    assert not is_demo_env()


def test_should_use_demo_mode_env_skips_network(monkeypatch):
    monkeypatch.setenv("SLOTHBRIEF_DEMO", "1")

    def boom(*_args, **_kwargs):
        raise AssertionError("Should not probe Ollama when SLOTHBRIEF_DEMO=1")

    monkeypatch.setattr("slothbrief.demo.requests.get", boom)
    enabled, reason = should_use_demo_mode()
    assert enabled is True
    assert reason == "env"


def test_should_use_demo_mode_falls_back_when_ollama_unreachable(monkeypatch):
    monkeypatch.delenv("SLOTHBRIEF_DEMO", raising=False)

    def fail(*_args, **_kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr("slothbrief.demo.requests.get", fail)
    assert is_ollama_reachable("http://127.0.0.1:11434") is False
    assert should_use_demo_mode("http://127.0.0.1:11434") == (True, "ollama_unreachable")


def test_should_use_demo_mode_uses_ollama_when_reachable(monkeypatch):
    monkeypatch.delenv("SLOTHBRIEF_DEMO", raising=False)

    class OkResponse:
        ok = True

    monkeypatch.setattr("slothbrief.demo.requests.get", lambda *_a, **_kw: OkResponse())
    assert should_use_demo_mode("http://127.0.0.1:11434") == (False, "ollama")


def test_loads_all_three_sample_chats():
    paths = list_sample_chats()
    assert [p.name for p in paths] == [
        "college_dsa_group.txt",
        "flatmates_group.txt",
        "gdg_club_group.txt",
    ]
    chats = load_sample_chats()
    assert len(chats) == 3
    assert all(text.strip() for text in chats.values())


def test_demo_pipeline_runs_real_filter_extractor_and_grounding_for_all_samples():
    chats = load_sample_chats()
    assert len(chats) == 3

    for filename, text in chats.items():
        result = run_demo_pipeline(text, user_names=("Ishaan", "Ishu"), sample_name=filename)
        assert result["demo"] is True
        assert result["demo_label"] == DEMO_LABEL
        assert result["metrics"].total_messages > 0
        assert result["metrics"].skipped_messages > 0
        assert result["metrics"].kept_messages > 0
        assert len(result["actions"].needs_you) >= 1
        assert result["summary"].summary
        assert result["actions"].unsupported_items_dropped == 0
        # Every returned item must be grounded in the kept messages.
        corpus = " ".join(m.text.casefold() for m in result["kept_messages"])
        for item in result["actions"].needs_you + result["actions"].action_items:
            assert item.evidence.casefold() in corpus


def test_demo_pipeline_scripted_summary_for_custom_chat():
    chat = (
        "21/10/2026, 09:00 - Rohan: Good morning!\n"
        "21/10/2026, 09:05 - Sneha: Ishaan, please submit the slides kal 5 pm tak.\n"
    )
    result = run_demo_pipeline(chat, user_names=("Ishaan", "Ishu"), sample_name=None)
    assert "Scripted preview" in result["summary"].summary
    assert result["metrics"].skipped_messages == 1
    assert result["metrics"].kept_messages == 1
    assert len(result["actions"].needs_you) == 1
    assert result["actions"].needs_you[0].deadline == "2026-10-22 17:00"


def test_demo_actions_runs_real_grounding_check(monkeypatch):
    from slothbrief.llm import ActionItem, ActionItemsResult

    messages = parse_whatsapp_export(
        "21/10/2026, 09:05 - Tanmay: Ishaan, please check question 4.\n"
    )

    def fake_rules(_msgs, user_names=()):
        return ActionItemsResult(
            needs_you=[
                ActionItem(
                    category="question",
                    tags=["QUESTION"],
                    task="Check question 4",
                    owner="Tanmay",
                    evidence="Ishaan, please check question 4.",
                ),
                ActionItem(
                    category="payment",
                    tags=["PAYMENT"],
                    task="Pay ₹999",
                    owner="Tanmay",
                    evidence="This quote is not in the chat",
                ),
            ],
            action_items=[],
        )

    monkeypatch.setattr("slothbrief.demo._rule_based_actions", fake_rules)
    result = extract_grounded_demo_actions(messages, user_names=("Ishaan",))
    assert len(result.needs_you) == 1
    assert result.needs_you[0].task == "Check question 4"
    assert result.unsupported_items_dropped == 1


def test_scripted_summarize_empty_messages():
    summary = scripted_summarize([])
    assert summary.summary == "No meaningful messages to summarize."
    assert summary.important_points == []


def test_streamlit_app_renders_demo_banner_and_needs_you(monkeypatch, tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("SLOTHBRIEF_DEMO", "1")
    fake_home = tmp_path / "home"
    fake_home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(fake_home))

    app_path = Path(__file__).resolve().parent.parent / "slothbrief" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=10)
    at.run()

    assert not at.exception
    assert any(DEMO_LABEL in w.value for w in at.warning)
    assert at.selectbox[0].label == "Load sample chat"
    assert any("Needs You" in m.value for m in at.markdown)

