from datetime import datetime

import pytest

from slothbrief.noise_filter import filter_messages, is_noise
from slothbrief.parser import ChatMessage


def make_message(text: str, kind: str = "message") -> ChatMessage:
    return ChatMessage(
        timestamp=datetime(2026, 10, 21, 9, 0),
        sender="Aditi",
        text=text,
        kind=kind,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Good morning",
        "gm",
        "Good night!",
        "ok",
        "Okay.",
        "👍",
        "🙏",
        "😂",
        "...",
        "",
    ],
)
def test_obvious_noise_is_skipped(text):
    assert is_noise(make_message(text))


@pytest.mark.parametrize(
    "text",
    [
        "Assignment due 21/10/2026",
        "Meet at 9:30 pm",
        "Please pay ₹500",
        "Rs. 1,200 for the tickets",
        "Is the lab tomorrow?",
        "Check https://example.com",
        "Ishaan, please call me",
    ],
)
def test_actionable_clues_are_never_skipped(text):
    assert not is_noise(make_message(text), names=["Ishaan"])


def test_configured_nickname_is_retained():
    assert not is_noise(
        make_message("Ishu, send the notes"),
        names=["Ishu"],
    )


def test_name_match_is_case_insensitive():
    assert not is_noise(
        make_message("ISHAAN please check"),
        names=["Ishaan"],
    )


def test_short_message_with_time_is_retained():
    assert not is_noise(make_message("at 8:30"))


def test_forwarded_greeting_is_skipped():
    assert is_noise(make_message("Forwarded: Good morning"))


def test_forwarded_actionable_message_is_retained():
    assert not is_noise(
        make_message("Forwarded: Pay ₹500 by 6 pm")
    )


def test_media_without_clues_is_skipped():
    assert is_noise(make_message("<Media omitted>", kind="media"))


def test_media_with_question_is_retained():
    assert not is_noise(make_message("Image attached, is this correct?"))


def test_filter_returns_kept_and_skipped():
    messages = [
        make_message("Good morning"),
        make_message("Assignment due 21/10/2026"),
        make_message("ok"),
        make_message("Ishaan, call me"),
    ]

    result = filter_messages(messages, names=["Ishaan"])

    assert [item.text for item in result.kept] == [
        "Assignment due 21/10/2026",
        "Ishaan, call me",
    ]
    assert [item.text for item in result.skipped] == [
        "Good morning",
        "ok",
    ]
