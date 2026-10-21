"""Source-grounded action-item extraction with 'Needs You' categorization,
Hinglish relative-deadline resolution, payment extraction, and hallucination grounding checks.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from slothbrief.llm import ActionItem, ActionItemsResult, validated_actions
from slothbrief.parser import ChatMessage
from slothbrief.prompts import ACTION_PROMPT
from slothbrief.summarizer import format_messages

# Explicit first-person commitments in English/Hinglish.
COMMITMENT_RE = re.compile(
    r"\b("
    r"i['’]?ll\s+(?:check|do|finish|submit|send|prepare|handle|review|complete)\b"
    r"|i\s+will\s+(?:check|do|finish|submit|send|prepare|handle|review|complete)\b"
    r"|i\s+can\s+(?:check|do|finish|submit|send|prepare|handle|review|complete)\b"
    r"|main\s+(?:check|kar|dekh|bhej|submit)\w*\b"
    r"|haan[, ]+\s*(?:main\s+)?(?:kar|dekh|bhej|submit)\w*\b"
    r")",
    re.IGNORECASE,
)

# Currency and payment amount pattern (₹, Rs, INR, Rupees)
AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?"
    r"|\b[\d,]+(?:\.\d{1,2})?\s*(?:rupees?|rs\.?)\b",
    re.IGNORECASE,
)

PAYMENT_KEYWORDS = re.compile(
    r"\b(?:pay|paid|gpay|phonepe|upi|split|splitwise|transfer|bhej(?:na|o|diya)?|de\s*dena|de\s*do|bill|rent|dues?|refund)\b",
    re.IGNORECASE,
)

# Only tag deadline when explicit deadline/event keyword is present
DEADLINE_EVENT_KEYWORDS = re.compile(
    r"\b(?:submit|submission|deadline|tak|last\s*date|before|by|quiz|exam|meeting|class)\b|\bdue\b(?!\s+to\b)",
    re.IGNORECASE,
)

# Completed / past-tense actions that do not require future attention
PAST_DONE_RE = re.compile(
    r"\b(?:paid|sent|transferred|done|submitted|recharged|cleared|bought|scheduled|received)\b",
    re.IGNORECASE,
)

# Incoming money (owed to user)
OWED_RE = re.compile(
    r"\b(?:transfer(?:ring)?|pay(?:ing)?|send(?:ing)?|gpay(?:ing)?)\b.*?\b(?:to|ko)\s*(?:ishaan|ishu|you)\b"
    r"|\b(?:pay|send|transfer)\s*you\s*back\b"
    r"|\b(?:share\s+to\s+ishaan)\b",
    re.IGNORECASE,
)

QUESTION_OR_REQUEST_RE = re.compile(
    r"\?|\b(?:please|pls|can\s*you|could\s*you|bata\s*do|bhej\s*do|check\s*karo|share|update)\b",
    re.IGNORECASE,
)

TIME_RE = re.compile(
    r"\b(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>[ap]\.?m\.?)\b"
    r"|\b(?P<h24>\d{1,2}):(?P<m24>\d{2})\b",
    re.IGNORECASE,
)

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _parse_time_of_day(text: str) -> tuple[int, int] | None:
    match = TIME_RE.search(text)
    if not match:
        baje_match = re.search(r"\b(?P<h>\d{1,2})\s*baje\b", text, re.IGNORECASE)
        if baje_match:
            h = int(baje_match.group("h"))
            if re.search(r"\b(?:shaam|raat)\b", text, re.IGNORECASE) and h < 12:
                h += 12
            return h, 0
        return None

    if match.group("ampm"):
        h = int(match.group("hour"))
        m = int(match.group("minute") or 0)
        ampm = match.group("ampm").lower().replace(".", "")
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        return h, m
    elif match.group("h24"):
        return int(match.group("h24")), int(match.group("m24"))

    return None


def resolve_relative_deadline(text: str, ref_time: datetime) -> str | None:
    """Resolve relative expressions to ISO date/time strings if deadline keywords are present."""
    lowered = text.casefold()

    # Rule 6: Must have a deadline/event keyword to be a deadline
    if not DEADLINE_EVENT_KEYWORDS.search(text):
        return None

    offset_days: int | None = None
    if re.search(r"\b(?:parso[n]?|day\s*after\s*tomorrow)\b", lowered):
        offset_days = 2
    elif re.search(r"\b(?:kal|tomorrow)\b", lowered):
        offset_days = 1
    elif re.search(r"\b(?:aaj|today|tonight)\b", lowered):
        offset_days = 0
    else:
        # Check day of week (e.g. "Friday at 10:00 am")
        for day_name, day_idx in WEEKDAYS.items():
            if re.search(rf"\b{day_name}\b", lowered):
                current_day = ref_time.weekday()
                diff = (day_idx - current_day) % 7
                offset_days = diff if diff > 0 else 7
                break

    time_tuple = _parse_time_of_day(text)

    if offset_days is not None:
        target_date = ref_time.date() + timedelta(days=offset_days)
        if time_tuple is not None:
            return f"{target_date.isoformat()} {time_tuple[0]:02d}:{time_tuple[1]:02d}"
        return target_date.isoformat()

    # If explicit time mentioned alongside deadline keyword on the same day
    if time_tuple is not None:
        target_date = ref_time.date()
        return f"{target_date.isoformat()} {time_tuple[0]:02d}:{time_tuple[1]:02d}"

    return None


def extract_amount(text: str) -> str | None:
    """Extract payment amount string from text."""
    match = AMOUNT_RE.search(text)
    return match.group(0).strip() if match else None


def filter_grounded_items(
    items: Sequence[ActionItem],
    messages: Sequence[ChatMessage],
) -> tuple[list[ActionItem], int]:
    """Drop any item whose evidence does not appear as a substring in the source chat."""
    if not items:
        return [], 0

    corpus = " ".join(m.text for m in messages)
    corpus_normalized = " ".join(corpus.casefold().split())

    grounded: list[ActionItem] = []
    dropped_count = 0

    for item in items:
        evidence = item.evidence.strip()
        evidence_normalized = " ".join(evidence.casefold().split())

        if evidence_normalized and evidence_normalized in corpus_normalized:
            grounded.append(item)
        else:
            dropped_count += 1

    return grounded, dropped_count


def _deduplicate_deadlines(items: list[ActionItem]) -> list[ActionItem]:
    """Within the same group, if two items resolve to the same date, keep the more specific one."""
    dated_items = [i for i in items if i.deadline]
    undated_items = [i for i in items if not i.deadline]

    # Map target date string YYYY-MM-DD -> list of items
    date_buckets: dict[str, list[ActionItem]] = {}
    for item in dated_items:
        d_str = (item.deadline or "").split(" ")[0]
        date_buckets.setdefault(d_str, []).append(item)

    kept_dated: list[ActionItem] = []
    for d_str, bucket in date_buckets.items():
        if len(bucket) == 1:
            kept_dated.append(bucket[0])
            continue

        # Keep items with specific times over date-only items
        with_time = [i for i in bucket if " " in (i.deadline or "")]
        if with_time:
            # If multiple have times, keep first or official announcement
            kept_dated.append(with_time[0])
        else:
            kept_dated.append(bucket[0])

    return kept_dated + undated_items


def _rule_based_actions(
    messages: list[ChatMessage],
    user_names: Iterable[str] = ("Ishaan", "Ishu"),
) -> ActionItemsResult:
    """Extract Needs You items and explicit first-person commitments."""
    user_name_list = [name.strip().casefold() for name in user_names if name.strip()]
    user_pattern = (
        re.compile(rf"\b(?:{'|'.join(re.escape(n) for n in user_name_list)})\b", re.IGNORECASE)
        if user_name_list
        else None
    )

    needs_you_items: list[ActionItem] = []
    action_items: list[ActionItem] = []

    seen_messages: set[str] = set()
    seen_commitments: set[tuple[str, str]] = set()

    for message in messages:
        text = message.text.strip()
        sender = message.sender or "Unknown"

        # Rule 2: Exclude messages whose sender matches configured user names
        sender_is_user = any(sender.casefold() == name for name in user_name_list)

        # Team Commitments (Rule 3): Other people's first-person commitments go to action_items
        if COMMITMENT_RE.search(text):
            commit_key = (sender.casefold(), text.casefold())
            if commit_key not in seen_commitments:
                seen_commitments.add(commit_key)
                action_items.append(
                    ActionItem(
                        category="commitment",
                        tags=["COMMITMENT"],
                        task=text,
                        owner=sender,
                        deadline=resolve_relative_deadline(text, message.timestamp),
                        amount=extract_amount(text),
                        evidence=text,
                    )
                )

        # For "Needs You", user cannot be the sender
        if sender_is_user:
            continue

        # Check completed action (Rule 4): skip past-tense done unless it directly asks user something
        is_past_done = bool(PAST_DONE_RE.search(text))
        has_direct_ask = bool(user_pattern and user_pattern.search(text) and QUESTION_OR_REQUEST_RE.search(text))
        if is_past_done and not has_direct_ask:
            continue

        # Check Owed to you (Rule 5)
        is_owed = bool(OWED_RE.search(text) and AMOUNT_RE.search(text))

        # Check Deadline (Rule 6): only with deadline keywords
        deadline_str = resolve_relative_deadline(text, message.timestamp)
        is_deadline = bool(deadline_str and DEADLINE_EVENT_KEYWORDS.search(text))

        # Check Payment request
        amount_str = extract_amount(text)
        is_payment = bool(amount_str and PAYMENT_KEYWORDS.search(text) and not is_owed and not is_past_done)

        # Check Question / Mention (Rule 3)
        is_question = bool(has_direct_ask or (user_pattern and user_pattern.search(text) and "?" in text))

        # Build list of tags for this message (Rule 1: One card per source message)
        tags: list[str] = []
        if is_owed:
            tags.append("OWED TO YOU")
        if is_deadline:
            tags.append("DEADLINE")
        if is_payment:
            tags.append("PAYMENT")
        if is_question and not is_owed:
            tags.append("QUESTION")

        # Must meet Needs You criteria (Rule 3)
        if tags and text.casefold() not in seen_messages:
            seen_messages.add(text.casefold())
            primary_cat = tags[0].lower().replace(" ", "_")
            needs_you_items.append(
                ActionItem(
                    category=primary_cat,
                    tags=tags,
                    task=text,
                    owner=sender,
                    deadline=deadline_str,
                    amount=amount_str,
                    evidence=text,
                )
            )

    # Rule 7: Deduplicate deadlines within group (keep more specific one)
    deduped_needs_you = _deduplicate_deadlines(needs_you_items)

    return ActionItemsResult(
        needs_you=deduped_needs_you,
        action_items=action_items,
        unsupported_items_dropped=0,
    )


def extract_action_items(
    messages: list[ChatMessage],
    user_names: Iterable[str] = ("Ishaan", "Ishu"),
) -> ActionItemsResult:
    """Extract action items with grounding verification and fallback."""
    if not messages:
        return ActionItemsResult(action_items=[], needs_you=[], unsupported_items_dropped=0)

    prompt = ACTION_PROMPT.format(messages=format_messages(messages))

    try:
        model_result = validated_actions(prompt)
    except RuntimeError:
        model_result = ActionItemsResult()

    # Grounding check: drop ungrounded hallucinations
    all_raw = list(model_result.needs_you) + list(model_result.action_items)
    if all_raw:
        grounded, dropped = filter_grounded_items(all_raw, messages)
        grounded_needs_you = [item for item in grounded if item.category in {"question", "mention", "deadline", "payment", "owed_to_you"}]
        grounded_action_items = [item for item in grounded if item not in grounded_needs_you]

        # Enrich relative deadlines if missing
        for item in grounded_needs_you + grounded_action_items:
            if not item.deadline:
                for msg in messages:
                    if item.evidence in msg.text:
                        item.deadline = resolve_relative_deadline(msg.text, msg.timestamp)
                        break

        deduped = _deduplicate_deadlines(grounded_needs_you)
        return ActionItemsResult(
            needs_you=deduped,
            action_items=grounded_action_items,
            unsupported_items_dropped=dropped,
        )

    # Fall back to reliable rule-based extraction
    return _rule_based_actions(messages, user_names=user_names)
