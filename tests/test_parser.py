from datetime import datetime
from pathlib import Path

import pytest

from slothbrief.parser import parse_whatsapp_export


def test_bracketed_12_hour_timestamp():
    messages = parse_whatsapp_export(
        "[21/10/26, 10:42 pm] Aditi: Hello!"
    )

    assert len(messages) == 1
    assert messages[0].timestamp == datetime(2026, 10, 21, 22, 42)
    assert messages[0].sender == "Aditi"
    assert messages[0].text == "Hello!"
    assert messages[0].kind == "message"


def test_android_24_hour_timestamp():
    messages = parse_whatsapp_export(
        "21/10/2026, 22:47 - Riya: Meeting tomorrow"
    )

    assert messages[0].timestamp == datetime(2026, 10, 21, 22, 47)
    assert messages[0].sender == "Riya"
    assert messages[0].text == "Meeting tomorrow"


def test_narrow_no_break_space_before_pm():
    messages = parse_whatsapp_export(
        "[21/10/26, 10:42\u202fpm] Aditi: Hello"
    )

    assert messages[0].timestamp == datetime(2026, 10, 21, 22, 42)


def test_four_digit_year_and_24_hour_time():
    messages = parse_whatsapp_export(
        "02/11/2026, 08:05 - Sam: Good morning"
    )

    assert messages[0].timestamp == datetime(2026, 11, 2, 8, 5)


def test_multiline_message_is_preserved():
    chat = (
        "[21/10/26, 10:42 pm] Ishaan: First line\n"
        "Second line\n"
        "Third line"
    )

    messages = parse_whatsapp_export(chat)

    assert len(messages) == 1
    assert messages[0].text == "First line\nSecond line\nThird line"


def test_multiline_message_does_not_merge_with_next():
    chat = (
        "[21/10/26, 10:42 pm] Ishaan: First\n"
        "Continuation\n"
        "[21/10/26, 10:43 pm] Aditi: Second"
    )

    messages = parse_whatsapp_export(chat)

    assert len(messages) == 2
    assert messages[0].text == "First\nContinuation"
    assert messages[1].text == "Second"


@pytest.mark.parametrize(
    ("body", "expected_kind"),
    [
        ("<Media omitted>", "media"),
        ("This message was deleted", "deleted"),
        ("Messages and calls are end-to-end encrypted.", "system"),
        ("X added Y", "system"),
    ],
)
def test_special_entries_are_classified(body, expected_kind):
    messages = parse_whatsapp_export(
        f"[21/10/26, 10:42 pm] Aditi: {body}"
    )

    assert messages[0].kind == expected_kind


def test_system_entry_without_sender_is_preserved():
    messages = parse_whatsapp_export(
        "21/10/26, 10:42 pm - "
        "Messages and calls are end-to-end encrypted."
    )

    assert len(messages) == 1
    assert messages[0].sender is None
    assert messages[0].kind == "system"
    assert "end-to-end encrypted" in messages[0].text


def test_hinglish_and_bengali_are_preserved():
    chat = (
        "[21/10/26, 10:42 pm] Aditi: Kal college aashbi?\n"
        "[21/10/26, 10:43 pm] Riya: আমি কাল আসব।"
    )

    messages = parse_whatsapp_export(chat)

    assert messages[0].text == "Kal college aashbi?"
    assert messages[1].text == "আমি কাল আসব।"


def test_empty_input_returns_empty_list():
    assert parse_whatsapp_export("") == []
    assert parse_whatsapp_export(" \n ") == []


def test_unrecognized_nonempty_input_raises():
    with pytest.raises(ValueError, match="No recognizable"):
        parse_whatsapp_export("This is not a WhatsApp export")


def test_sample_export_has_expected_entries():
    sample = Path("tests/fixtures/parser_samples.txt").read_text(
        encoding="utf-8"
    )

    messages = parse_whatsapp_export(sample)

    assert len(messages) == 8
    assert messages[1].text == (
        "Haan, kal 11:59 pm tak.\n"
        "Please check question 4 also."
    )
    assert messages[2].text == "Okay, I'll check question 4."
    assert messages[3].kind == "media"
    assert messages[4].kind == "deleted"
    assert messages[6].kind == "system"
    assert messages[7].kind == "system"


def test_empty_export_pipeline_handles_gracefully(tmp_path):
    from slothbrief.actions import extract_action_items
    from slothbrief.metrics import calculate_metrics
    from slothbrief.noise_filter import filter_messages
    from slothbrief.store import ChatStore

    messages = parse_whatsapp_export("\ufeff   \n\t\n")
    assert messages == []

    filtered = filter_messages(messages, names=["Ishaan"])
    assert filtered.kept == []
    assert filtered.skipped == []

    metrics = calculate_metrics(messages, filtered.kept, filtered.skipped)
    assert metrics.total_messages == 0
    assert metrics.noise_reduction_percent == 0.0
    assert metrics.minutes_saved == 0.0

    actions = extract_action_items(filtered.kept, user_names=["Ishaan"])
    assert actions.needs_you == []
    assert actions.action_items == []
    assert actions.unsupported_items_dropped == 0

    store = ChatStore(tmp_path / "empty.sqlite3")
    assert store.import_messages("EmptyGroup", messages) == 0


def test_unicode_and_emoji_sender_names():
    chat = (
        "21/10/2026, 09:00 - রিয়া 🌟: কাল meeting আছে?\n"
        "21/10/2026, 09:02 - Zoë Müller 🚀: Yes, at 10:30 am.\n"
        "[21/10/26, 9:05 am] Aarav 😎: Okay\n"
    )

    messages = parse_whatsapp_export(chat)

    assert len(messages) == 3
    assert messages[0].sender == "রিয়া 🌟"
    assert messages[0].text == "কাল meeting আছে?"
    assert messages[1].sender == "Zoë Müller 🚀"
    assert messages[2].sender == "Aarav 😎"


def test_multiline_message_with_continuation_clue_is_kept():
    from slothbrief.noise_filter import filter_messages

    chat = (
        "21/10/2026, 10:00 - Tanmay: Hey everyone\n"
        "Please submit the lab sheet here:\n"
        "https://example.com/lab-3\n"
        "21/10/2026, 10:02 - Rohan: ok\n"
    )

    messages = parse_whatsapp_export(chat)
    assert len(messages) == 2
    assert messages[0].text == (
        "Hey everyone\n"
        "Please submit the lab sheet here:\n"
        "https://example.com/lab-3"
    )

    filtered = filter_messages(messages, names=["Ishaan"])
    assert len(filtered.kept) == 1
    assert filtered.kept[0].sender == "Tanmay"
    assert len(filtered.skipped) == 1
    assert filtered.skipped[0].sender == "Rohan"

