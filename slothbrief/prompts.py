"""Prompt templates designed for faithful, source-grounded chat digests."""

SUMMARY_PROMPT = """You summarize exported group-chat messages for a person who missed them.

Rules:
- Use only facts explicitly present in the supplied messages.
- Do not invent context, decisions, names, dates, or explanations.
- Never state that a payment or task was completed unless a message explicitly states it was done (e.g., 'paid', 'sent', 'transferred').
- State unfulfilled requests or reminders strictly as requests (e.g., 'Kabir asked Ishaan to pay the ₹899 WiFi bill', 'Sneha requested Ishaan to deploy the portal by 9 pm').
- Preserve uncertainty and disagreements.
- Focus on meaningful updates, decisions, questions, and useful context.
- Ignore greetings, reactions, and repetitive chatter.
- Write a concise summary and a short list of important points.
- Return valid JSON only, with keys "summary" and "important_points".

MESSAGES:
{messages}
"""

ACTION_PROMPT = """Extract concrete tasks, commitments, and follow-ups from this group chat.

Recognize that an action can be expressed as:
- A direct request: "Please check question 4."
- A commitment or acceptance: "I'll check it", "I'll do it", "haan, kar dunga".
- A clear responsibility stated in Hinglish, Bengali, or another language.
- A specific agreed task with a deadline.

Rules:
- Use only actions supported by the messages. Do not invent tasks.
- A person replying that they will do a requested task is a commitment.
- If the speaker clearly makes the commitment, use their sender name as owner.
- Use a deadline only when the chat states one. Preserve relative wording such as "tomorrow" if no exact date is stated.
- A scheduled meeting may be included as a coordination item only if someone must attend or prepare; otherwise leave it in the summary.
- Do not treat an unanswered question, suggestion, or vague discussion as an assigned task.
- Include a short exact quote or faithful excerpt as evidence for every item.
- If there are no clear tasks or commitments, return an empty array.
- Return valid JSON only, with key "action_items".
- Each item must contain "task", "owner", "deadline", and "evidence".
- Use null for an unknown owner or deadline.

MESSAGES:
{messages}
"""
