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


def test_noise_only_chat_skips_everything():
    from slothbrief.metrics import calculate_metrics
    from slothbrief.parser import parse_whatsapp_export

    chat = (
        "21/10/2026, 08:00 - Messages and calls are end-to-end encrypted.\n"
        "21/10/2026, 08:05 - Rohan: Good morning!\n"
        "21/10/2026, 08:06 - Priya: gm\n"
        "21/10/2026, 08:07 - Aman: <Media omitted>\n"
        "21/10/2026, 08:08 - Riya: This message was deleted\n"
        "21/10/2026, 08:09 - Kabir: 😂😂😂\n"
        "21/10/2026, 08:10 - Sneha: ok\n"
    )

    messages = parse_whatsapp_export(chat)
    result = filter_messages(messages, names=["Ishaan"])
    metrics = calculate_metrics(messages, result.kept, result.skipped)

    assert result.kept == []
    assert len(result.skipped) == len(messages)
    assert metrics.noise_reduction_percent == 100.0


def test_unicode_and_emoji_name_retained_by_noise_filter():
    messages = [
        ChatMessage(
            timestamp=datetime(2026, 10, 21, 9, 0),
            sender="Riya 🌟",
            text="gm",
            kind="message",
        ),
        ChatMessage(
            timestamp=datetime(2026, 10, 21, 9, 1),
            sender="Aarav 🚀",
            text="Zoë Müller, notes ready",
            kind="message",
        ),
        ChatMessage(
            timestamp=datetime(2026, 10, 21, 9, 2),
            sender="রিয়া",
            text="Good morning Zoë 😊",
            kind="message",
        ),
    ]

    result = filter_messages(messages, names=["Zoë Müller", "Zoë 😊"])

    assert len(result.kept) == 2
    assert len(result.skipped) == 1
    assert result.skipped[0].sender == "Riya 🌟"


def test_actionable_clue_overrides_noise_classification():
    # Without _has_actionable_clue, these would be dropped because their
    # stripped form is in GREETINGS/ACKNOWLEDGEMENTS or kind is media/deleted.
    assert not is_noise(make_message("gm?"), names=[])
    assert not is_noise(make_message("done?"), names=[])
    assert not is_noise(make_message("ok?", kind="message"), names=[])
    assert not is_noise(
        make_message("<Media omitted> Ishaan, check this?", kind="media"),
        names=["Ishaan"],
    )
    assert not is_noise(
        make_message("Forwarded: ok ₹500"),
        names=[],
    )


