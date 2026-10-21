"""Evaluation script for SlothBrief on the demo chat datasets.
Measures heuristic noise filtering, Gemma 3:4b local inference latency,
summary generation, and grounding check performance.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from slothbrief.actions import extract_action_items, filter_grounded_items
from slothbrief.metrics import calculate_metrics
from slothbrief.noise_filter import filter_messages
from slothbrief.parser import parse_whatsapp_export
from slothbrief.summarizer import summarize_messages


def evaluate_demo_dataset(file_path: Path, user_names: list[str] = ("Ishaan", "Ishu")) -> dict:
    raw_text = file_path.read_text(encoding="utf-8-sig")
    parsed = parse_whatsapp_export(raw_text)

    # 1. Noise Filter timing
    t0 = time.perf_counter()
    filtered = filter_messages(parsed, names=user_names)
    filter_time_ms = round((time.perf_counter() - t0) * 1000, 2)

    # 2. Gemma local inference (Summarization + Action extraction)
    t_llm = time.perf_counter()
    summary = summarize_messages(filtered.kept)
    actions = extract_action_items(filtered.kept, user_names=user_names)
    llm_latency_sec = round(time.perf_counter() - t_llm, 2)

    # 3. Grounding check verification
    all_items = list(actions.needs_you) + list(actions.action_items)
    grounded, dropped = filter_grounded_items(all_items, filtered.kept)

    # 4. Metrics calculation
    metrics = calculate_metrics(parsed, filtered.kept, filtered.skipped, brief_text=summary.summary)

    return {
        "file": file_path.name,
        "total_messages": len(parsed),
        "kept_messages": len(filtered.kept),
        "skipped_messages": len(filtered.skipped),
        "noise_reduction_percent": metrics.noise_reduction_percent,
        "minutes_saved": metrics.minutes_saved,
        "needs_you_count": len(actions.needs_you),
        "team_commitments_count": len(actions.action_items),
        "grounded_items": len(grounded),
        "unsupported_dropped": dropped,
        "heuristic_filter_ms": filter_time_ms,
        "gemma_inference_sec": llm_latency_sec,
    }


def run_full_eval():
    sample_dir = Path(__file__).parent / "sample_data"
    demo_files = [
        sample_dir / "college_dsa_group.txt",
        sample_dir / "gdg_club_group.txt",
        sample_dir / "flatmates_group.txt",
    ]

    print("\n" + "=" * 65)
    print(" 🦥 SLOTHBRIEF EVALUATION REPORT (Measured on Apple Silicon)")
    print("=" * 65)

    results = []
    total_messages = 0
    total_skipped = 0
    total_needs_you = 0
    total_llm_time = 0.0

    for f in demo_files:
        if not f.exists():
            continue
        print(f"Running evaluation on {f.name}...")
        res = evaluate_demo_dataset(f)
        results.append(res)
        total_messages += res["total_messages"]
        total_skipped += res["skipped_messages"]
        total_needs_you += res["needs_you_count"]
        total_llm_time += res["gemma_inference_sec"]

        print(f"  • Messages: {res['total_messages']} (Kept: {res['kept_messages']}, Skipped: {res['skipped_messages']})")
        print(f"  • Noise Reduction: {res['noise_reduction_percent']}% | Est. Time Saved: ~{res['minutes_saved']} min")
        print(f"  • 'Needs You' items: {res['needs_you_count']} | Team Commitments: {res['team_commitments_count']}")
        print(f"  • Gemma 3:4b Latency: {res['gemma_inference_sec']}s (Filter: {res['heuristic_filter_ms']}ms)")
        print(f"  • Grounding Check: {res['grounded_items']} verified, {res['unsupported_dropped']} dropped")
        print("-" * 65)

    summary = {
        "model": "gemma3:4b (via Ollama)",
        "hardware": "Apple Silicon (MacBook Air)",
        "datasets_evaluated": len(results),
        "total_messages": total_messages,
        "total_noise_skipped": total_skipped,
        "total_needs_you_alerts": total_needs_you,
        "average_gemma_latency_per_chat_sec": round(total_llm_time / max(1, len(results)), 2),
        "details": results,
    }

    print(f"OVERALL SUMMARY across 3 demo groups:")
    print(f"  Total Messages Scanned:  {total_messages}")
    print(f"  Total Noise Skipped:     {total_skipped} (avg {round(total_skipped / total_messages * 100, 1)}%)")
    print(f"  Actionable 'Needs You':  {total_needs_you} items")
    print(f"  Avg Gemma Latency/Chat:  {summary['average_gemma_latency_per_chat_sec']}s")
    print("=" * 65 + "\n")

    Path("eval_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    run_full_eval()
