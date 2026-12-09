#!/usr/bin/env python3
"""
The one command for the eval.

    python run_eval.py                         # grade every committed run, print the comparison (free, no API calls)
    python run_eval.py --run gpt-6-luna        # run the engine on all 60 messages, then grade it with the same harness
    python run_eval.py --run gpt-6-luna --limit 5

Committed runs are graded with the hand-checked refusal labels in results/*_refusal_labels.json.
A fresh run produces new replies, so those labels no longer apply to it: it is graded with the
engine's own 'refused' flag, which agreed with the hand labels on 51-53 of 54 items (see NOTES.md).
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent

# (column name, outputs file, hand refusal labels)
COMMITTED_RUNS = [
    ("baseline", "results/baseline_outputs.jsonl", "results/baseline_refusal_labels.json"),
    ("4.1-mini", "results/engine_outputs.jsonl", "results/engine_refusal_labels.json"),
    ("5-nano", "results/engine_nano_outputs.jsonl", "results/engine_nano_refusal_labels.json"),
    ("6-luna", "results/engine_luna_outputs.jsonl", "results/engine_luna_refusal_labels.json"),
]


def run_python(args: list[str]) -> None:
    """Run one of our scripts; stop if it fails."""
    print("$ python " + " ".join(args))
    result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        sys.exit(result.returncode)


def summary_path(outputs: str) -> Path:
    """Where grade.py writes its summary for this outputs file (fixed labels)."""
    stem = Path(outputs).stem.replace("_outputs", "")
    return ROOT / "results" / f"{stem}_grades_labels_fixed.json"


def pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


def print_table(columns: list[tuple[str, dict]]) -> None:
    rows = [
        ("phone precision", lambda s: pct(s["leads"]["phone"]["precision"])),
        ("phone recall", lambda s: pct(s["leads"]["phone"]["recall"])),
        ("name recall", lambda s: pct(s["leads"]["name"]["recall"])),
        ("branch recall", lambda s: pct(s["leads"]["preferred_branch"]["recall"])),
        ("replies w/ unsupported number", lambda s: f"{s['groundedness_numbers']['flagged']}/{s['groundedness_numbers']['of']}"),
        ("correct refusal", lambda s: pct(s["refusals"]["correct_refusal"]["rate"])),
        ("false refusal", lambda s: pct(s["refusals"]["false_refusal"]["rate"])),
        ("script match (all)", lambda s: pct(s["script_match"]["ALL"]["rate"])),
        ("script match (romanized)", lambda s: pct(s["script_match"]["ne_latin"]["rate"])),
        ("calls / message", lambda s: f"{s['calls_latency_cost']['calls_per_message']:.2f}"),
        ("latency mean", lambda s: f"{s['calls_latency_cost']['latency_mean_s']:.2f}s"),
        ("latency p95", lambda s: f"{s['calls_latency_cost']['latency_p95_s']:.2f}s"),
        ("cost, 60 messages", lambda s: f"${s['calls_latency_cost']['cost_total_usd']:.4f}"),
    ]
    width = 30
    print()
    print(f"{'':<{width}}" + "".join(f"{name:>12}" for name, _ in columns))
    for label, get in rows:
        print(f"{label:<{width}}" + "".join(f"{get(s):>12}" for _, s in columns))
    print()
    print("Refusal rates use hand labels for committed runs. Cost = API-reported tokens x list price in grade.py.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run and/or grade, then print the comparison table")
    ap.add_argument("--run", metavar="MODEL", help="run the engine with this model first (costs API calls)")
    ap.add_argument("--limit", type=int, default=0, help="with --run: only the first N messages")
    args = ap.parse_args()

    columns = []
    for name, outputs, labels in COMMITTED_RUNS:
        run_python(["grade.py", "--outputs", outputs, "--refusal-labels", labels])
        columns.append((name, json.loads(summary_path(outputs).read_text(encoding="utf-8"))))

    if args.run:
        outputs = f"results/fresh_{args.run}_outputs.jsonl"
        engine_args = ["engine.py", "--model", args.run, "--out", outputs]
        if args.limit:
            engine_args += ["--limit", str(args.limit)]
        run_python(engine_args)
        if args.limit:
            print(f"(--limit {args.limit}: only those messages were run; grading needs all 60, so stopping here)")
            return
        run_python(["grade.py", "--outputs", outputs])
        columns.append((f"fresh {args.run}"[:12], json.loads(summary_path(outputs).read_text(encoding="utf-8"))))

    print_table(columns)


if __name__ == "__main__":
    main()
