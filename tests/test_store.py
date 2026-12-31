from datetime import datetime
from pathlib import Path

import pytest

from slothbrief.parser import ChatMessage
from slothbrief.store import ChatStore


def msg(minute: int, text: str, sender: str = "Aditi") -> ChatMessage:
    return ChatMessage(
        timestamp=datetime(2026, 10, 21, 9, minute),
        sender=sender,
        text=text,
    )


@pytest.fixture
def store(tmp_path: Path) -> ChatStore:
    return ChatStore(tmp_path / "test.sqlite3")


def test_import_inserts_messages_and_deduplicates(store):
    messages = [msg(1, "Hello"), msg(2, "Assignment due tomorrow")]

    assert store.import_messages("College", messages) == 2
    assert store.import_messages("College", messages) == 0
    assert len(store.get_unprocessed("College")) == 2


def test_groups_have_separate_message_sets(store):
    store.import_messages("Family", [msg(1, "Dinner?")])
    store.import_messages("College", [msg(2, "Lab at 10")])

    assert len(store.get_unprocessed("Family")) == 1
    assert len(store.get_unprocessed("College")) == 1


def test_new_import_after_digest_is_unprocessed(store):
    store.import_messages("College", [msg(1, "Old message")])
    first_batch = store.get_unprocessed("College")

    store.save_digest(
        "College",
        "Old message summarized",
        [first_batch[0].id],
        metrics={"processed": 1},
    )

    store.import_messages("College", [msg(2, "New message")])

    new_batch = store.get_unprocessed("College")
    assert len(new_batch) == 1
    assert new_batch[0].message.text == "New message"


def test_digest_marks_only_its_source_messages_processed(store):
    store.import_messages(
        "College",
        [msg(1, "One"), msg(2, "Two"), msg(3, "Three")],
    )
    batch = store.get_unprocessed("College")

    store.save_digest("College", "Summary", [batch[0].id, batch[1].id])

    remaining = store.get_unprocessed("College")
    assert [item.message.text for item in remaining] == ["Three"]


def test_cursor_advances_after_saved_digest(store):
    store.import_messages("College", [msg(1, "First"), msg(2, "Second")])
    batch = store.get_unprocessed("College")

    assert store.get_cursor("College") is None

    store.save_digest("College", "Brief", [item.id for item in batch])

    assert store.get_cursor("College") == datetime(2026, 10, 21, 9, 2)


def test_history_contains_summary_and_metrics(store):
    store.import_messages("Family", [msg(1, "Dinner at 7")])
    item = store.get_unprocessed("Family")[0]

    store.save_digest(
        "Family",
        "Dinner is at 7",
        [item.id],
        metrics={"minutes_saved": 2},
    )

    history = store.get_digest_history("Family")

    assert len(history) == 1
    assert history[0]["summary"] == "Dinner is at 7"
    assert history[0]["metrics"]["minutes_saved"] == 2


def test_cannot_save_digest_for_unknown_group(store):
    with pytest.raises(ValueError, match="Unknown group"):
        store.save_digest("Missing", "Summary", [1])


def test_cannot_save_digest_with_foreign_message_id(store):
    store.import_messages("Family", [msg(1, "Family message")])
    store.import_messages("College", [msg(2, "College message")])

    college_id = store.get_unprocessed("College")[0].id

    with pytest.raises(ValueError, match="do not belong"):
        store.save_digest("Family", "Wrong source", [college_id])

    # The failed operation must not consume the Family message.
    assert len(store.get_unprocessed("Family")) == 1


def test_overlapping_duplicate_import_inserts_only_new_messages(store):
    first = [msg(1, "Assignment due tomorrow"), msg(2, "Lab moved to room 3")]
    second = [msg(2, "Lab moved to room 3"), msg(3, "Quiz on Friday at 10 am")]

    assert store.import_messages("College", first) == 2
    assert store.import_messages("College", second) == 1

    # Re-importing the exact same messages with Unicode/emoji also deduplicates.
    unicode_msg = [msg(4, "Notes sent 🚀", sender="Zoë 🌟")]
    assert store.import_messages("College", unicode_msg) == 1
    assert store.import_messages("College", unicode_msg) == 0

    unprocessed = store.get_unprocessed("College")
    assert [item.message.text for item in unprocessed] == [
        "Assignment due tomorrow",
        "Lab moved to room 3",
        "Quiz on Friday at 10 am",
        "Notes sent 🚀",
    ]

