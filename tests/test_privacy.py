"""Strict privacy test: Verifies that the SlothBrief pipeline makes NO external network calls.
Any socket connection outside localhost (127.0.0.1, ::1) will fail immediately.
"""

import socket
from datetime import datetime

import pytest

from slothbrief.actions import _rule_based_actions, filter_grounded_items
from slothbrief.metrics import calculate_metrics
from slothbrief.noise_filter import filter_messages
from slothbrief.parser import parse_whatsapp_export
from slothbrief.store import ChatStore


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch):
    """Enforce that socket connections are strictly local-only."""
    orig_connect = socket.socket.connect

    def guarded_connect(self, address):
        host = address[0] if isinstance(address, tuple) else address
        allowed_hosts = {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
        if host not in allowed_hosts and not str(host).startswith("127."):
            raise PermissionError(
                f"Privacy violation! Attempted external network call to: {host}. "
                f"SlothBrief requires 100% local operation."
            )
        return orig_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


def test_full_pipeline_is_strictly_local(tmp_path):
    sample_chat = """19/10/2026, 09:30 - Messages and calls are end-to-end encrypted.
19/10/2026, 09:31 - Aditi: Good morning! ☀️
19/10/2026, 09:32 - Tanmay: Ishaan, can you check question 4 on DSA?
19/10/2026, 09:33 - Ishaan: Haan, kal 11:59 pm tak submit karna hai.
19/10/2026, 09:34 - Riya: Okay, I'll check question 4.
19/10/2026, 09:35 - Rohit: Please send ₹500 for wifi via GPay.
"""

    # 1. Parse
    messages = parse_whatsapp_export(sample_chat)
    assert len(messages) == 6

    # 2. Filter noise
    filtered = filter_messages(messages, names=["Ishaan"])
    assert len(filtered.kept) == 4
    assert len(filtered.skipped) == 2

    # 3. Calculate metrics
    metrics = calculate_metrics(messages, filtered.kept, filtered.skipped)
    assert metrics.total_messages == 6
    assert metrics.noise_reduction_percent > 0

    # 4. Extract action items locally
    actions = _rule_based_actions(filtered.kept, user_names=["Ishaan"])
    assert len(actions.needs_you) >= 2
    assert len(actions.action_items) >= 1

    # 5. Verify Grounding locally
    grounded, dropped = filter_grounded_items(actions.needs_you + actions.action_items, filtered.kept)
    assert len(grounded) >= 3
    assert dropped == 0

    # 6. SQLite store operations (in memory / local tmp)
    test_db = tmp_path / "privacy_test.sqlite3"
    store = ChatStore(db_path=test_db)
    inserted = store.import_messages("PrivacyGroup", filtered.kept)
    assert inserted == 4

    store.save_digest(
        group_name="PrivacyGroup",
        summary="Local summary generated without internet.",
        message_ids=[1, 2, 3, 4],
        metrics=metrics.to_dict(),
    )

    history = store.get_digest_history("PrivacyGroup")
    assert len(history) == 1
