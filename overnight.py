"""Headless overnight runner for SlothBrief:
Scans inbox, generates morning briefs, stores history, and triggers macOS notifications.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from slothbrief.actions import extract_action_items
from slothbrief.metrics import calculate_metrics
from slothbrief.noise_filter import filter_messages
from slothbrief.parser import parse_whatsapp_export
from slothbrief.store import ChatStore
from slothbrief.summarizer import summarize_messages


def send_macos_notification(title: str, subtitle: str, message: str) -> bool:
    """Send a native macOS notification using osascript."""
    script = (
        f'display notification "{message}" '
        f'with title "{title}" '
        f'subtitle "{subtitle}"'
    )
    try:
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True)
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def run_overnight(
    inbox_dir: Path,
    briefs_dir: Path,
    user_names: list[str] = ("Ishaan", "Ishu"),
) -> str:
    inbox_dir.mkdir(parents=True, exist_ok=True)
    briefs_dir.mkdir(parents=True, exist_ok=True)

    txt_files = list(inbox_dir.glob("*.txt"))
    if not txt_files:
        print(f"[SlothBrief] No chat exports found in {inbox_dir}")
        return ""

    store = ChatStore()
    today_str = datetime.now().strftime("%Y-%m-%d")
    brief_file = briefs_dir / f"{today_str}.md"

    total_parsed = 0
    total_skipped = 0
    total_minutes_saved = 0.0
    needs_you_count = 0

    report_lines: list[str] = [
        f"# 🦥 SlothBrief Morning Digest — {today_str}\n",
        "*Automated overnight group-chat summary generated locally on your Mac.*\n",
    ]

    for file_path in txt_files:
        group_name = file_path.stem.replace("_", " ").title()
        print(f"[SlothBrief] Processing: {group_name} ({file_path.name})...")

        raw_text = file_path.read_text(encoding="utf-8-sig")
        try:
            parsed = parse_whatsapp_export(raw_text)
        except ValueError as exc:
            print(f"[SlothBrief] Warning: Skipping {file_path.name}: {exc}")
            continue

        filtered = filter_messages(parsed, names=user_names)
        if not filtered.kept:
            continue

        # Import to SQLite store
        store.import_messages(group_name, filtered.kept)
        unprocessed = store.get_unprocessed(group_name)
        messages_to_process = [item.message for item in unprocessed] or filtered.kept
        message_ids = [item.id for item in unprocessed] or [1]

        summary = summarize_messages(messages_to_process)
        actions = extract_action_items(messages_to_process, user_names=user_names)

        # Calculate metrics including brief text
        metrics = calculate_metrics(parsed, filtered.kept, filtered.skipped, brief_text=summary.summary)

        total_parsed += metrics.total_messages
        total_skipped += metrics.skipped_messages
        total_minutes_saved += metrics.minutes_saved
        needs_you_count += len(actions.needs_you)

        # Save to store
        try:
            store.save_digest(
                group_name=group_name,
                summary=summary.summary,
                message_ids=message_ids,
                metrics=metrics.to_dict(),
            )
        except Exception:
            pass

        report_lines.append(f"## 📱 {group_name}")
        report_lines.append(f"*{metrics.total_messages} messages read · {metrics.noise_reduction_percent}% noise filtered · ~{metrics.minutes_saved} min saved*\n")

        if actions.needs_you:
            report_lines.append("### 🚨 Needs You")
            for item in actions.needs_you:
                due_info = f" **[Due: {item.deadline}]**" if item.deadline else ""
                amt_info = f" **[Amount: {item.amount}]**" if item.amount else ""
                tags_badge = " · ".join(item.tags) if item.tags else item.category.upper()
                report_lines.append(f"- **{tags_badge}**: {item.task}{due_info}{amt_info} *(From: {item.owner})*")
            report_lines.append("")

        report_lines.append("### 📝 Summary")
        report_lines.append(f"{summary.summary}\n")

        if summary.important_points:
            report_lines.append("**Key Points:**")
            for pt in summary.important_points:
                report_lines.append(f"- {pt}")
            report_lines.append("")

        if actions.action_items:
            report_lines.append("### 🤝 Team Commitments")
            for act in actions.action_items:
                report_lines.append(f"- **{act.owner or 'Unassigned'}**: {act.task}")
            report_lines.append("")

        report_lines.append("---\n")

    # Add Lazy Payoff footer
    report_lines.append("## 🦥 The Lazy Payoff")
    report_lines.append(f"- **Total messages scanned:** {total_parsed}")
    report_lines.append(f"- **Junk & noise skipped:** {total_skipped} messages")
    report_lines.append(f"- **Items needing you:** {needs_you_count}")
    report_lines.append(f"- **Estimated time saved today:** ~{round(total_minutes_saved, 1)} minutes\n")

    content = "\n".join(report_lines)
    brief_file.write_text(content, encoding="utf-8")
    print(f"[SlothBrief] Daily brief written to: {brief_file}")

    # Fire macOS notification
    notif_msg = f"{len(txt_files)} groups read. {needs_you_count} items need you. ~{round(total_minutes_saved, 1)} min saved."
    send_macos_notification(
        title="🦥 SlothBrief Morning Digest",
        subtitle=f"Ready for {today_str}",
        message=notif_msg,
    )

    return content


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Headless overnight runner for SlothBrief")
    parser.add_argument(
        "--inbox",
        type=Path,
        default=Path.home() / "SlothBrief" / "inbox",
        help="Path to folder containing WhatsApp .txt exports",
    )
    parser.add_argument(
        "--briefs",
        type=Path,
        default=Path.home() / "SlothBrief" / "briefs",
        help="Directory to save generated markdown briefs",
    )
    args = parser.parse_args()

    run_overnight(inbox_dir=args.inbox, briefs_dir=args.briefs)
