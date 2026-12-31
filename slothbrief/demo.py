"""Deterministic demo mode that runs without Ollama.

Only the Ollama LLM summary step is replaced with a scripted summary.
Parsing, noise filtering, "Needs You" rule extraction, Hinglish deadline
resolution, metrics, and the grounding check all run for real.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, Sequence

import requests

from slothbrief.actions import (
    _deduplicate_deadlines,
    _rule_based_actions,
    filter_grounded_items,
)
from slothbrief.llm import ActionItemsResult, OLLAMA_URL, SummaryResult
from slothbrief.metrics import calculate_metrics
from slothbrief.noise_filter import filter_messages
from slothbrief.parser import ChatMessage, parse_whatsapp_export

DEMO_LABEL = "Demo mode: scripted summary, no AI model"
SAMPLE_DATA_DIR = Path(__file__).resolve().parent.parent / "sample_data"

SAMPLE_DISPLAY_NAMES: dict[str, str] = {
    "college_dsa_group.txt": "College DSA Group",
    "flatmates_group.txt": "Flatmates Group",
    "gdg_club_group.txt": "GDG Club Group",
}

_TRUTHY = {"1", "true", "yes", "on"}

SCRIPTED_SUMMARIES: dict[str, SummaryResult] = {
    "college_dsa_group.txt": SummaryResult(
        summary=(
            "Prof. Sen posted Dynamic Programming Assignment 3 due tomorrow "
            "(2026-10-22) at 11:59 pm with no late extensions, and reminded "
            "the class that Lab Quiz 2 is on Friday at 10:00 am in Lab 3. "
            "Priya asked about memoization vs tabulation; Prof. Sen said either "
            "works with O(N*W) complexity. Tanmay asked Ishaan to check question "
            "4 edge cases, and Riya offered to prepare the sample testcase diagram."
        ),
        important_points=[
            "Assignment 3 (Dynamic Programming) submission deadline: kal 11:59 pm tak.",
            "Question 4 accepts memoization or bottom-up tabulation with O(N*W) complexity.",
            "Tanmay asked Ishaan to check edge cases in question 4 (Ishaan tested 0 capacity).",
            "Riya will prepare the sample testcase diagram for the team.",
            "Lab Quiz 2 is scheduled for Friday at 10:00 am in Lab 3.",
        ],
    ),
    "flatmates_group.txt": SummaryResult(
        summary=(
            "Kabir reminded Ishaan that the ₹899 WiFi recharge is due today via "
            "the Airtel Thanks app, and Ishaan replied that he is paying it now. "
            "Rahul said he will transfer his ₹300 share to Ishaan by evening. "
            "Kabir also noted the maid will not come tomorrow due to Durga Puja "
            "immersion, so Rahul suggested ordering lunch from Swiggy."
        ),
        important_points=[
            "WiFi bill of ₹899 is due today; Kabir asked Ishaan to pay via Airtel Thanks app.",
            "Ishaan replied that he is paying ₹899 now.",
            "Rahul will transfer his ₹300 share to Ishaan by evening.",
            "No maid tomorrow due to Durga Puja immersion; lunch from Swiggy suggested.",
        ],
    ),
    "gdg_club_group.txt": SummaryResult(
        summary=(
            "Sneha shared the sticker printing invoice (₹1,450 total, ₹290 each "
            "to Vikram via GPay); Ishaan paid and Vikram confirmed receipt. "
            "Sneha asked Ishaan to deploy the latest registration portal by "
            "tonight 9 pm (Ishaan plans to push before 8:30 pm). Ankit will "
            "review sponsor banners before 6 pm, and there is a meeting with "
            "the Dean tomorrow at 11:30 am for auditorium approval."
        ),
        important_points=[
            "Sticker printing invoice is ₹1,450 (₹290 share each via GPay to Vikram).",
            "Ishaan paid ₹290 via UPI and Vikram confirmed receipt.",
            "Sneha asked Ishaan to deploy the registration portal by tonight 9 pm.",
            "Ankit will review sponsor banner graphics before 6 pm.",
            "Meeting with the Dean tomorrow at 11:30 am for auditorium approval.",
        ],
    ),
}


def is_demo_env() -> bool:
    """Return True when SLOTHBRIEF_DEMO is set to a truthy value."""
    return os.environ.get("SLOTHBRIEF_DEMO", "").strip().casefold() in _TRUTHY


def is_ollama_reachable(url: str | None = None, *, timeout: float = 0.6) -> bool:
    """Return True if a local Ollama server responds to /api/tags."""
    target = (url or OLLAMA_URL).rstrip("/")
    try:
        response = requests.get(f"{target}/api/tags", timeout=timeout)
        return response.ok
    except requests.RequestException:
        return False


def should_use_demo_mode(ollama_url: str | None = None) -> tuple[bool, str]:
    """Decide whether to run in demo mode and return (enabled, reason)."""
    if is_demo_env():
        return True, "env"
    if not is_ollama_reachable(ollama_url):
        return True, "ollama_unreachable"
    return False, "ollama"


def list_sample_chats(sample_dir: Path | None = None) -> list[Path]:
    """Return the sample WhatsApp export files in deterministic order."""
    directory = sample_dir or SAMPLE_DATA_DIR
    if not directory.exists():
        return []
    return sorted(directory.glob("*.txt"), key=lambda path: path.name)


def load_sample_chats(sample_dir: Path | None = None) -> dict[str, str]:
    """Load all sample chat exports mapped by filename."""
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in list_sample_chats(sample_dir)
    }


def display_name_for_sample(filename: str) -> str:
    """Return a friendly display label for a sample chat filename."""
    if filename in SAMPLE_DISPLAY_NAMES:
        return SAMPLE_DISPLAY_NAMES[filename]
    return Path(filename).stem.replace("_", " ").title()


def scripted_summarize(
    messages: Sequence[ChatMessage],
    *,
    sample_name: str | None = None,
) -> SummaryResult:
    """Return a deterministic scripted summary with no AI model call."""
    if not messages:
        return SummaryResult(
            summary="No meaningful messages to summarize.",
            important_points=[],
        )

    if sample_name and sample_name in SCRIPTED_SUMMARIES:
        return SCRIPTED_SUMMARIES[sample_name].model_copy(deep=True)

    senders = list(dict.fromkeys(m.sender or "Unknown" for m in messages))
    preview_points = [
        f"{m.sender or 'Unknown'}: {m.text.splitlines()[0][:140]}"
        for m in messages[:4]
    ]
    return SummaryResult(
        summary=(
            f"Scripted preview of {len(messages)} filtered message(s) "
            f"from {len(senders)} participant(s) ({', '.join(senders[:5])}). "
            "Run locally with Ollama (gemma3:4b) for an AI-written summary."
        ),
        important_points=preview_points,
    )


def extract_grounded_demo_actions(
    kept_messages: list[ChatMessage],
    user_names: Iterable[str] = ("Ishaan", "Ishu"),
) -> ActionItemsResult:
    """Run the real rule-based extractor and the real grounding check."""
    if not kept_messages:
        return ActionItemsResult(
            needs_you=[],
            action_items=[],
            unsupported_items_dropped=0,
        )

    raw = _rule_based_actions(kept_messages, user_names=user_names)
    grounded_needs, dropped_needs = filter_grounded_items(raw.needs_you, kept_messages)
    grounded_actions, dropped_actions = filter_grounded_items(
        raw.action_items, kept_messages
    )
    deduped_needs = _deduplicate_deadlines(grounded_needs)

    return ActionItemsResult(
        needs_you=deduped_needs,
        action_items=grounded_actions,
        unsupported_items_dropped=dropped_needs + dropped_actions,
    )


def run_demo_pipeline(
    chat_text: str,
    *,
    user_names: Iterable[str] = ("Ishaan", "Ishu"),
    sample_name: str | None = None,
) -> dict:
    """Run the full demo pipeline with real parsing, filtering, extraction, and grounding."""
    parsed = parse_whatsapp_export(chat_text)
    filtered = filter_messages(parsed, names=user_names)
    summary = scripted_summarize(filtered.kept, sample_name=sample_name)
    actions = extract_grounded_demo_actions(filtered.kept, user_names=user_names)
    metrics = calculate_metrics(
        parsed,
        filtered.kept,
        filtered.skipped,
        brief_text=summary.summary,
    )

    return {
        "parsed_messages": parsed,
        "kept_messages": filtered.kept,
        "skipped_messages": filtered.skipped,
        "summary": summary,
        "actions": actions,
        "metrics": metrics,
        "demo": True,
        "demo_label": DEMO_LABEL,
    }
