"""Conservative rule-based filtering of obvious WhatsApp noise."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from slothbrief.parser import ChatMessage


# A URL is a strong reason to retain a message.
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)

# Common numeric dates: 21/10/2026, 21-10-26, 21.10.2026.
DATE_RE = re.compile(
    r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"
)

# Clock times: 9:30, 09:30 pm, 9:30 a.m.
TIME_RE = re.compile(
    r"\b\d{1,2}:\d{2}(?::\d{2})?"
    r"(?:\s*[ap]\.?m\.?)?\b",
    re.IGNORECASE,
)

# Monetary values such as ₹500, Rs. 500, INR 500 or 1,500 rupees.
AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?"
    r"|\b[\d,]+(?:\.\d{1,2})?\s*(?:rupees?|rs\.?)\b",
    re.IGNORECASE,
)

FORWARD_MARKER_RE = re.compile(
    r"^\s*(?:forwarded|forwarded many times)\s*:",
    re.IGNORECASE,
)

# Deliberately small: expand only when you see common harmless variants.
GREETINGS = {
    "good morning",
    "good night",
    "good evening",
    "good afternoon",
    "gm",
    "gn",
    "hi",
    "hello",
    "hey",
    "hii",
    "heyy",
}

ACKNOWLEDGEMENTS = {
    "ok",
    "okay",
    "kk",
    "k",
    "thanks",
    "thank you",
    "thx",
    "ty",
    "👍",
    "🙏",
    "👌",
    "🙂",
    "😊",
    "😂",
    "❤️",
    "❤",
    "done",
    "hmm",
    "hm",
    "yes",
    "yep",
    "no",
    "nope",
}


@dataclass(frozen=True)
class FilteredBatch:
    kept: list[ChatMessage]
    skipped: list[ChatMessage]


def _has_actionable_clue(text: str, names: Iterable[str]) -> bool:
    """Return true when a message has a clue that should prevent skipping."""
    if "?" in text:
        return True

    if URL_RE.search(text):
        return True

    if DATE_RE.search(text) or TIME_RE.search(text):
        return True

    if AMOUNT_RE.search(text):
        return True

    lowered = text.casefold()
    for name in names:
        candidate = name.strip()
        if candidate and re.search(
            rf"(?<!\w){re.escape(candidate.casefold())}(?!\w)",
            lowered,
        ):
            return True

    return False


def _normalized_for_match(text: str) -> str:
    """Normalize case and surrounding punctuation for short-noise matching."""
    return text.casefold().strip().strip(" \t.!?,;:~")


def is_noise(
    message: ChatMessage,
    names: Iterable[str] = (),
) -> bool:
    """
    Return True only for entries that appear safe to skip.

    Any configured personal-name match or actionable clue overrides
    noise classification. Media and system entries without clues are
    considered skippable.
    """
    text = message.text.strip()

    if _has_actionable_clue(text, names):
        return False

    if message.kind in {"media", "system", "deleted"}:
        return True

    normalized = _normalized_for_match(text)
    clean_words = re.sub(r"[^\w\s]", "", text).strip().casefold()

    if not normalized:
        return True

    if normalized in GREETINGS or normalized in ACKNOWLEDGEMENTS or clean_words in GREETINGS:
        return True

    # An obvious forwarded greeting or short acknowledgement is noise.
    if FORWARD_MARKER_RE.match(text):
        forwarded_body = FORWARD_MARKER_RE.sub("", text).strip()
        if _normalized_for_match(forwarded_body) in GREETINGS | ACKNOWLEDGEMENTS:
            return True

    # Emoji-only and punctuation-only messages are commonly low-value.
    if not re.search(r"[\w]", text, flags=re.UNICODE):
        return True

    return False


def filter_messages(
    messages: Iterable[ChatMessage],
    names: Iterable[str] = (),
) -> FilteredBatch:
    """Partition messages into retained and safely-skipped entries."""
    name_list = tuple(names)
    kept: list[ChatMessage] = []
    skipped: list[ChatMessage] = []

    for message in messages:
        if is_noise(message, names=name_list):
            skipped.append(message)
        else:
            kept.append(message)

    return FilteredBatch(kept=kept, skipped=skipped)
