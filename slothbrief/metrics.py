"""Metrics calculation for SlothBrief: noise skipped, words saved, and time saved."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from slothbrief.parser import ChatMessage

READING_SPEED_WPM = 200.0


@dataclass(frozen=True)
class DigestMetrics:
    total_messages: int
    kept_messages: int
    skipped_messages: int
    skipped_words: int
    minutes_saved: float
    noise_reduction_percent: float

    def to_dict(self) -> dict[str, float | int]:
        return {
            "total_messages": self.total_messages,
            "kept_messages": self.kept_messages,
            "skipped_messages": self.skipped_messages,
            "skipped_words": self.skipped_words,
            "minutes_saved": self.minutes_saved,
            "noise_reduction_percent": self.noise_reduction_percent,
        }


def count_words(text: str) -> int:
    return len(text.strip().split())


def calculate_minutes_saved(total_words: int, brief_words: int) -> float:
    """Calculate minutes saved: (total_words - brief_words) / 200 wpm, floored at 0."""
    return max(0.0, round((total_words - brief_words) / READING_SPEED_WPM, 1))


def calculate_metrics(
    parsed: Sequence[ChatMessage],
    kept: Sequence[ChatMessage],
    skipped: Sequence[ChatMessage],
    brief_text: str | None = None,
) -> DigestMetrics:
    total = len(parsed)
    kept_count = len(kept)
    skipped_count = len(skipped)

    total_words = sum(count_words(msg.text) for msg in parsed)
    skipped_words = sum(count_words(msg.text) for msg in skipped)

    if brief_text is not None:
        brief_words = count_words(brief_text)
        minutes_saved = calculate_minutes_saved(total_words, brief_words)
    else:
        minutes_saved = max(0.0, round(skipped_words / READING_SPEED_WPM, 1))

    reduction = round((skipped_count / total * 100.0), 1) if total > 0 else 0.0

    return DigestMetrics(
        total_messages=total,
        kept_messages=kept_count,
        skipped_messages=skipped_count,
        skipped_words=skipped_words,
        minutes_saved=minutes_saved,
        noise_reduction_percent=reduction,
    )
