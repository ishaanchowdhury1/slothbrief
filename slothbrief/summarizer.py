"""Chunked map-reduce summaries for longer group-chat exports."""

from slothbrief.llm import SummaryResult, validated_summary
from slothbrief.prompts import SUMMARY_PROMPT
from slothbrief.parser import ChatMessage


def format_messages(messages: list[ChatMessage]) -> str:
    return "\n".join(
        f"[{message.timestamp.isoformat(timespec='minutes')}] "
        f"{message.sender}: {message.text}"
        for message in messages
    )


def chunk_messages(
    messages: list[ChatMessage], *, chunk_size: int = 35
) -> list[list[ChatMessage]]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")
    return [messages[i : i + chunk_size] for i in range(0, len(messages), chunk_size)]


def summarize_messages(
    messages: list[ChatMessage], *, chunk_size: int = 35
) -> SummaryResult:
    """Summarize each chunk, then combine chunk summaries into one digest."""
    if not messages:
        return SummaryResult(summary="No meaningful messages to summarize.", important_points=[])

    chunks = chunk_messages(messages, chunk_size=chunk_size)
    partials: list[SummaryResult] = []

    for chunk in chunks:
        prompt = SUMMARY_PROMPT.format(messages=format_messages(chunk))
        partials.append(validated_summary(prompt))

    if len(partials) == 1:
        return partials[0]

    combined = "\n\n".join(
        f"Chunk {index + 1} summary:\n{part.summary}\n"
        f"Important points: {'; '.join(part.important_points)}"
        for index, part in enumerate(partials)
    )
    reduce_prompt = SUMMARY_PROMPT.format(messages=combined)
    return validated_summary(reduce_prompt)
