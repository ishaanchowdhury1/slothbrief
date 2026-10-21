"""Parser for common WhatsApp plain-text export formats."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from dateutil import parser as date_parser


MessageKind = Literal["message", "system", "media", "deleted"]


@dataclass(frozen=True)
class ChatMessage:
    timestamp: datetime
    sender: str | None
    text: str
    kind: MessageKind = "message"


DATE_PATTERN = r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}"
TIME_PATTERN = (
    r"\d{1,2}:\d{2}"
    r"(?::\d{2})?"
    r"(?:\s*[ap]\.?m\.?)?"
)

BRACKETED_HEADER = re.compile(
    rf"^\[(?P<date>{DATE_PATTERN}),\s*"
    rf"(?P<time>{TIME_PATTERN})\]\s*"
    rf"(?P<body>.*)$",
    re.IGNORECASE,
)

ANDROID_HEADER = re.compile(
    rf"^(?P<date>{DATE_PATTERN}),\s*"
    rf"(?P<time>{TIME_PATTERN})\s*-\s*"
    rf"(?P<body>.*)$",
    re.IGNORECASE,
)

MEDIA_MARKERS = {
    "<media omitted>",
    "image omitted",
    "video omitted",
    "audio omitted",
    "sticker omitted",
    "gif omitted",
}

DELETED_MARKERS = {
    "this message was deleted",
    "you deleted this message",
}

SYSTEM_PHRASES = (
    "messages and calls are end-to-end encrypted",
    "changed the subject",
    "changed this group's icon",
    "added ",
    " removed ",
    " left",
    "joined using this group's invite link",
)


def normalize_spaces(value: str) -> str:
    """Normalize special spaces used in some WhatsApp exports."""
    return (
        value.replace("\u202f", " ")
        .replace("\u00a0", " ")
        .replace("\u2009", " ")
        .strip()
    )


def parse_timestamp(date_text: str, time_text: str) -> datetime:
    """Parse numeric dates as day-first and support 12/24-hour clocks."""
    combined = f"{normalize_spaces(date_text)} {normalize_spaces(time_text)}"
    return date_parser.parse(
        combined,
        dayfirst=True,
        yearfirst=False,
        fuzzy=False,
    )


def split_sender(body: str) -> tuple[str | None, str]:
    """Split a sender prefix from a message body when a colon is present."""
    if ":" not in body:
        return None, body.strip()

    sender, text = body.split(":", maxsplit=1)
    sender = sender.strip()

    if not sender:
        return None, body.strip()

    return sender, text.lstrip()


def classify(text: str, sender: str | None) -> MessageKind:
    """Identify media placeholders, deleted messages and system entries."""
    normalized = normalize_spaces(text).casefold()

    if normalized in DELETED_MARKERS:
        return "deleted"

    if normalized in MEDIA_MARKERS or normalized.startswith("<media omitted>"):
        return "media"

    if sender is None:
        return "system"

    if any(phrase in normalized for phrase in SYSTEM_PHRASES):
        return "system"

    return "message"


def parse_whatsapp_export(content: str) -> list[ChatMessage]:
    """
    Parse bracketed iOS-style or unbracketed Android-style exports.

    Lines without a recognized timestamp header are appended to the
    current message, preserving multiline text. Unrecognized nonempty
    files raise ValueError instead of silently returning no messages.
    """
    content = content.lstrip("\ufeff")
    lines = content.splitlines()

    messages: list[ChatMessage] = []
    timestamp: datetime | None = None
    sender: str | None = None
    text_lines: list[str] = []

    def flush() -> None:
        nonlocal timestamp, sender, text_lines

        if timestamp is None:
            return

        text = "\n".join(text_lines).strip()
        messages.append(
            ChatMessage(
                timestamp=timestamp,
                sender=sender,
                text=text,
                kind=classify(text, sender),
            )
        )

        timestamp = None
        sender = None
        text_lines = []

    for raw_line in lines:
        line = normalize_spaces(raw_line)

        match = BRACKETED_HEADER.match(line)
        if match is None:
            match = ANDROID_HEADER.match(line)

        if match is not None:
            flush()

            date_text = match.group("date")
            time_text = match.group("time")

            try:
                timestamp = parse_timestamp(date_text, time_text)
            except (ValueError, OverflowError) as exc:
                raise ValueError(
                    f"Could not parse WhatsApp timestamp: "
                    f"{date_text}, {time_text}"
                ) from exc

            sender, body = split_sender(match.group("body"))
            text_lines = [body]
        elif timestamp is not None:
            text_lines.append(raw_line)

    flush()

    if content.strip() and not messages:
        raise ValueError(
            "No recognizable WhatsApp timestamped messages found. "
            "Check the export format and date/time layout."
        )

    return messages
