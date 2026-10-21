from datetime import datetime

from slothbrief.metrics import calculate_metrics, calculate_minutes_saved
from slothbrief.parser import ChatMessage


def test_calculate_metrics():
    t = datetime(2026, 10, 21, 9, 0)
    parsed = [
        ChatMessage(timestamp=t, sender="A", text="Good morning everyone! Have a great day ahead!"),
        ChatMessage(timestamp=t, sender="B", text="ok"),
        ChatMessage(timestamp=t, sender="C", text="Important meeting at 10 am"),
    ]
    skipped = parsed[:2]
    kept = parsed[2:]

    # Without brief_text
    metrics = calculate_metrics(parsed, kept, skipped)
    assert metrics.total_messages == 3
    assert metrics.kept_messages == 1
    assert metrics.skipped_messages == 2
    assert metrics.skipped_words == 9
    assert metrics.minutes_saved == round(9 / 200.0, 1)

    # With brief_text: (total_words - brief_words) / 200
    # total_words in parsed: 8 + 1 + 5 = 14 words
    # brief_words: 4 words ("Meeting at 10 am")
    # (14 - 4) / 200 = 10 / 200 = 0.05 -> round to 0.1
    brief_metrics = calculate_metrics(parsed, kept, skipped, brief_text="Meeting at 10 am")
    assert brief_metrics.minutes_saved == 0.1


def test_minutes_saved_floored_at_zero():
    # If brief has more words than parsed chat, it must be floored at 0.0
    assert calculate_minutes_saved(total_words=50, brief_words=100) == 0.0
    assert calculate_minutes_saved(total_words=450, brief_words=50) == 2.0
