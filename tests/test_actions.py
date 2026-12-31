from datetime import datetime

from slothbrief.actions import (
    _rule_based_actions,
    filter_grounded_items,
    resolve_relative_deadline,
)
from slothbrief.llm import ActionItem
from slothbrief.parser import ChatMessage


def msg(sender: str, text: str, minute: int) -> ChatMessage:
    return ChatMessage(
        timestamp=datetime(2026, 10, 21, 9, minute),
        sender=sender,
        text=text,
        kind="text",
    )


def test_extracts_explicit_first_person_commitment():
    result = _rule_based_actions(
        [msg("Riya", "Okay, I'll check question 4.", 1)]
    )

    assert len(result.action_items) == 1
    item = result.action_items[0]
    assert item.owner == "Riya"
    assert "check question 4" in item.task
    assert item.evidence == item.task


def test_does_not_assign_question_or_deadline_to_nearby_person():
    messages = [
        msg("Aditi", "Kal DSA assignment submit karna hai?", 1),
        msg("Ishaan", "Haan, kal 11:59 pm tak.", 2),
        msg("Ishaan", "Please check question 4 also.", 3),
        msg("Riya", "Okay, I'll check question 4.", 4),
    ]

    result = _rule_based_actions(messages)

    assert len(result.action_items) == 1
    assert result.action_items[0].owner == "Riya"
    assert result.action_items[0].task == "Okay, I'll check question 4."


def test_returns_empty_when_no_explicit_commitment():
    messages = [
        msg("Aditi", "Can someone check question 4?", 1),
        msg("Ishaan", "Assignment due tomorrow.", 2),
    ]

    assert _rule_based_actions(messages).action_items == []


def test_deduplicates_repeated_commitment():
    messages = [
        msg("Riya", "I'll check question 4.", 1),
        msg("Riya", "I'll check question 4.", 2),
    ]

    result = _rule_based_actions(messages)
    assert len(result.action_items) == 1


def test_resolve_relative_deadline_hinglish_and_english():
    base_time = datetime(2026, 10, 21, 10, 0)  # Wednesday

    # Tomorrow with time & deadline keyword
    assert resolve_relative_deadline("kal 11:59 pm tak submit karna hai", base_time) == "2026-10-22 23:59"
    assert resolve_relative_deadline("submission tomorrow at 9:30 am", base_time) == "2026-10-22 09:30"

    # Day after tomorrow (parso) with deadline keyword
    assert resolve_relative_deadline("parso subah 10 baje exam hai", base_time) == "2026-10-23 10:00"

    # Today / tonight
    assert resolve_relative_deadline("aaj shaam 5 baje tak submit karo", base_time) == "2026-10-21 17:00"


def test_non_deadline_relative_phrase_is_not_a_deadline():
    base_time = datetime(2026, 10, 21, 10, 0)
    # Rule 6: "kal maid nahi aayegi" has no deadline/event keywords, so it must return None
    assert resolve_relative_deadline("kal maid nahi aayegi due to puja", base_time) is None


def test_excludes_user_own_messages_from_needs_you():
    # Rule 2: User's own messages should never appear in Needs You
    messages = [
        msg("Ishaan", "Haan, kal 11:59 pm tak submit karna hai.", 1),
        msg("Ishaan", "Paid ₹290 to Vikram via UPI.", 2),
        msg("Tanmay", "Ishaan, can you review the code?", 3),
    ]
    result = _rule_based_actions(messages, user_names=["Ishaan"])

    assert len(result.needs_you) == 1
    assert result.needs_you[0].owner == "Tanmay"
    assert "review the code" in result.needs_you[0].task


def test_completed_actions_excluded_from_needs_you():
    # Rule 4: Completed/past payments or tasks do not need action
    messages = [
        msg("Rohan", "Paid ₹500 for the tickets.", 1),
        msg("Sneha", "Submitted the project file.", 2),
        msg("Kabir", "Reminder: Wifi recharge due today. Bill is ₹899.", 3),
    ]
    result = _rule_based_actions(messages, user_names=["Ishaan"])

    assert len(result.needs_you) == 1
    assert result.needs_you[0].owner == "Kabir"


def test_incoming_money_tagged_as_owed_to_you():
    # Rule 5: Money coming to user is tagged "OWED TO YOU"
    messages = [
        msg("Rahul", "I'll transfer my ₹300 share to Ishaan by evening.", 1),
    ]
    result = _rule_based_actions(messages, user_names=["Ishaan"])

    assert len(result.needs_you) == 1
    item = result.needs_you[0]
    assert "OWED TO YOU" in item.tags
    assert item.amount == "₹300"


def test_one_card_per_source_message_with_merged_tags():
    # Rule 1: A message with question, deadline, and payment produces 1 card with merged tags
    messages = [
        msg("Kabir", "Reminder: Wifi recharge due today. Bill is ₹899. Ishaan, can you pay via Airtel Thanks app?", 1),
    ]
    result = _rule_based_actions(messages, user_names=["Ishaan"])

    assert len(result.needs_you) == 1
    item = result.needs_you[0]
    assert set(item.tags) == {"DEADLINE", "PAYMENT", "QUESTION"}
    assert item.amount == "₹899"


def test_deduplicate_deadlines_keeps_more_specific_time():
    # Rule 7: If one item has date-only and another has date+time for the same day, keep the specific one
    messages = [
        msg("Aditi", "Kal DSA assignment submit karna hai?", 1),
        msg("Prof. Sen", "Submission deadline is kal 11:59 pm tak.", 2),
    ]
    result = _rule_based_actions(messages, user_names=["Ishaan"])

    # Prof. Sen's 23:59 specific deadline should be preferred
    assert len(result.needs_you) == 1
    assert result.needs_you[0].deadline == "2026-10-22 23:59"
    assert result.needs_you[0].owner == "Prof. Sen"


def test_filter_grounded_items_drops_hallucinations():
    source_messages = [
        msg("Aditi", "I'll submit the final slide deck tomorrow.", 1)
    ]

    valid_item = ActionItem(
        task="Submit final slide deck",
        owner="Aditi",
        evidence="submit the final slide deck",
    )
    fake_item = ActionItem(
        task="Pay for flight tickets",
        owner="Aditi",
        evidence="Aditi agreed to book tickets for everyone",
    )

    grounded, dropped = filter_grounded_items([valid_item, fake_item], source_messages)

    assert len(grounded) == 1
    assert grounded[0].task == "Submit final slide deck"
    assert dropped == 1


def test_hinglish_deadlines_kal_parso_aaj_resolve_from_fixed_sent_date():
    sent_date = datetime(2026, 3, 30, 14, 0)  # Month-end boundary: March has 31 days

    assert resolve_relative_deadline("Aaj report submit karna hai", sent_date) == "2026-03-30"
    assert resolve_relative_deadline("Kal assignment deadline hai", sent_date) == "2026-03-31"
    assert resolve_relative_deadline("Parso quiz hai", sent_date) == "2026-04-01"
    assert resolve_relative_deadline("Parso shaam 6 baje meeting hai", sent_date) == "2026-04-01 18:00"
    assert resolve_relative_deadline("Aaj 9:30 pm tak submit", sent_date) == "2026-03-30 21:30"
    assert resolve_relative_deadline("Kal 10 am exam", sent_date) == "2026-03-31 10:00"


def test_grounding_check_drops_altered_and_missing_quotes():
    source_messages = [
        msg("Sneha", "Please submit the proposal by Friday 5 pm.", 1),
    ]

    exact_quote = ActionItem(
        task="Submit proposal",
        owner="Sneha",
        evidence="submit the proposal by Friday 5 pm",
    )
    altered_quote = ActionItem(
        task="Submit proposal early",
        owner="Sneha",
        evidence="submit the proposal by Thursday 5 pm",
    )
    fabricated_quote = ActionItem(
        task="Send bank details",
        owner="Sneha",
        evidence="Transfer ₹2000 to my account tonight",
    )

    grounded, dropped = filter_grounded_items(
        [exact_quote, altered_quote, fabricated_quote],
        source_messages,
    )

    assert [item.task for item in grounded] == ["Submit proposal"]
    assert dropped == 2


def test_extract_action_items_drops_ungrounded_model_quotes(monkeypatch):
    from slothbrief.actions import extract_action_items
    from slothbrief.llm import ActionItemsResult

    source_messages = [
        msg("Tanmay", "Ishaan, please check question 4 before lab.", 1),
    ]

    def fake_validated_actions(_prompt):
        return ActionItemsResult(
            needs_you=[
                ActionItem(
                    category="question",
                    task="Check question 4",
                    owner="Tanmay",
                    evidence="please check question 4 before lab",
                ),
                ActionItem(
                    category="payment",
                    task="Pay ₹999 for dinner",
                    owner="Tanmay",
                    evidence="Ishaan owes ₹999 for dinner tonight",
                ),
            ],
            action_items=[],
        )

    monkeypatch.setattr("slothbrief.actions.validated_actions", fake_validated_actions)
    result = extract_action_items(source_messages, user_names=["Ishaan"])

    assert len(result.needs_you) == 1
    assert result.needs_you[0].task == "Check question 4"
    assert result.unsupported_items_dropped == 1

