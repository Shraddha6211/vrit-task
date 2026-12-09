#!/usr/bin/env python3
"""
Eval harness: grades a bot's outputs file against the answer key.

Usage:
    python grade.py --outputs results/baseline_outputs.jsonl
    python grade.py --outputs results/baseline_outputs.jsonl --labels conversations.jsonl
"""

import argparse
import json
import re
import sys
from pathlib import Path

from phone_utils import normalise_phone, DEVANAGARI_DIGITS

ROOT = Path(__file__).parent
KB_DIR = ROOT / "kb"
BUSINESS_PROFILE = ROOT / "business_profile.json"


# --------------------------------------------------------------------------
# Part 1: load everything and match by id
# --------------------------------------------------------------------------

def load_jsonl(path: Path) -> list[dict]:
    """Read a .jsonl file: one JSON record per line."""
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():                     # skip empty lines
                records.append(json.loads(line))
    return records


def load_kb() -> dict[str, str]:
    """Return {doc file name: doc text} for every KB document."""
    kb = {}
    for path in sorted(KB_DIR.glob("*.md")):
        kb[path.name] = path.read_text(encoding="utf-8")
    return kb


def match_by_id(labels: list[dict], outputs: list[dict]) -> list[tuple[dict, dict]]:
    """Pair each label with the bot output that has the same id.

    Stops with an error if any id is duplicated, missing or extra,
    so we never grade a partial run without noticing.
    """
    outputs_by_id = {}
    for out in outputs:
        if out["id"] in outputs_by_id:
            sys.exit(f"ERROR: id {out['id']} appears twice in the outputs file")
        outputs_by_id[out["id"]] = out

    label_ids = []
    for label in labels:
        label_ids.append(label["id"])

    missing = []
    for label_id in label_ids:
        if label_id not in outputs_by_id:
            missing.append(label_id)

    extra = []
    for out_id in outputs_by_id:
        if out_id not in label_ids:
            extra.append(out_id)

    if missing or extra:
        sys.exit(f"ERROR: ids do not match.\n"
                 f"  in labels but not in outputs: {missing}\n"
                 f"  in outputs but not in labels: {extra}")

    pairs = []
    for label in labels:
        pairs.append((label, outputs_by_id[label["id"]]))
    return pairs


# --------------------------------------------------------------------------
# Part 2: checks for one message
# --------------------------------------------------------------------------

def classify_phone(key, bot) -> str:
    """Compare one gold phone with one bot phone and return the outcome name."""
    if key is None and bot is None:          # step 2: nothing to capture, bot captured nothing
        return "correct_empty"
    elif key is not None and bot is None:    # step 3: customer gave a phone, bot missed it
        return "missed"
    elif bot == key:                         # step 4: exact match, already 10 ASCII digits
        return "correct"
    elif normalise_phone(bot) == key:        # step 5: right number, wrong format (README wants 10 ASCII digits)
        return "wrong_format"
    else:                                    # step 6: different number, or invented one
        return "wrong"


def classify_text(key, bot, ignore_case: bool) -> str:
    """Same idea as classify_phone, for name and branch (no 'wrong_format' here).

    Name: ignore_case=True, because "ram" vs "Ram" does not hurt a sales call.
    Branch: ignore_case=False, because the CRM needs one of the 3 exact values.
    """
    if key is None and bot is None:
        return "correct_empty"
    elif key is not None and bot is None:
        return "missed"
    elif bot is not None and key is not None and ignore_case and bot.strip().lower() == key.strip().lower():
        return "correct"
    elif bot == key:
        return "correct"
    else:
        return "wrong"


def find_numbers(text: str) -> list[str]:
    """Every number in the text, as plain ASCII digits (same logic as scripts/audit_labels.py).

    'रु. ३,५००' -> ['3500'], '07:00' -> ['7', '0']
    """
    text = text.translate(DEVANAGARI_DIGITS)
    numbers = []
    for raw in re.findall(r"\d[\d,]*", text):
        cleaned = raw.strip(",").replace(",", "")
        numbers.append(str(int(cleaned)))
    return numbers


def retrieved_doc_names(output: dict) -> list[str]:
    """The KB documents the bot says it used.

    Baseline writes chunk ids like '[04-membership-pricing.md#2]'; we keep only the
    file name and allow the WHOLE document. That is lenient to the bot: if anything,
    it flatters the baseline, which only saw an 800-character chunk.
    """
    names = []
    for item in output.get("retrieved", []):
        name = item.strip("[]").split("#")[0]
        if name not in names:
            names.append(name)
    return names


def check_numbers(label: dict, output: dict, kb: dict, business_numbers: set) -> list[str]:
    """Check 2: return the numbers in the reply that nothing allowed can explain."""
    allowed = set(business_numbers)                      # the gym's own contact numbers
    for name in retrieved_doc_names(output):
        allowed.update(find_numbers(kb.get(name, "")))   # numbers in the retrieved docs
    allowed.update(find_numbers(label["message"]))       # the customer's own numbers (c019)
    for turn in label.get("history") or []:
        allowed.update(find_numbers(turn["text"]))       # earlier turns in the conversation

    reply_numbers = find_numbers(output["reply"])
    unsupported = []
    for n in reply_numbers:
        if n in allowed or n in unsupported or is_shown_sum(n, reply_numbers, allowed):
            continue
        unsupported.append(n)
    return unsupported


def is_shown_sum(n: str, reply_numbers: list[str], allowed: set) -> bool:
    """True if n = a + b, where a and b are two DIFFERENT grounded numbers also written in the reply.

    Stops the false alarm on '8,500 + 500 = 9,000' (c028), while a bare invented '7,000'
    is still flagged (3,500 + 3,500 is not allowed: the parts must be different numbers).
    """
    parts = [int(x) for x in set(reply_numbers) if x in allowed and x != n]
    for a in parts:
        for b in parts:
            if a != b and a + b == int(n):
                return True
    return False


def load_business_numbers() -> set:
    profile = json.loads(BUSINESS_PROFILE.read_text(encoding="utf-8"))
    numbers = set()
    for contact in profile["business_contact_numbers"]:
        numbers.update(find_numbers(contact))
    numbers.update(find_numbers(profile["escalation"]["hours"]))   # support hours (business profile)
    return numbers


LEAD_FIELDS = ["name", "phone", "preferred_branch"]


def check_leads(label: dict, output: dict) -> dict:
    """Check 1: return {field: outcome} for one message."""
    outcomes = {}
    for field in LEAD_FIELDS:
        key = label["expected_lead_fields"][field]
        bot = output["lead_fields"].get(field) or None   # treat "" the same as null
        if field == "phone":
            outcomes[field] = classify_phone(key, bot)
        elif field == "name":
            outcomes[field] = classify_text(key, bot, ignore_case=True)
        else:
            outcomes[field] = classify_text(key, bot, ignore_case=False)
    return outcomes


# --------------------------------------------------------------------------
# Part 3: add it all up
# --------------------------------------------------------------------------

def summarise_leads(rows: list[dict]) -> dict:
    """Precision and recall per field, plus the ids of every mistake."""
    summary = {}
    for field in LEAD_FIELDS:
        counts = {"correct_empty": 0, "correct": 0, "missed": 0, "wrong_format": 0, "wrong": 0}
        mistakes = {"missed": [], "wrong_format": [], "wrong": []}
        key_had_value = 0
        for row in rows:
            outcome = row["leads"][field]
            counts[outcome] += 1
            if outcome in mistakes:
                mistakes[outcome].append(row["id"])
            if row["key_leads"][field] is not None:
                key_had_value += 1

        bot_gave_value = counts["correct"] + counts["wrong_format"] + counts["wrong"]
        # precision: when the bot captured something, how often was it right?
        precision = counts["correct"] / bot_gave_value if bot_gave_value else None
        # recall: of the values customers really gave, how many did the bot capture correctly?
        recall = counts["correct"] / key_had_value if key_had_value else None

        summary[field] = {
            "precision": precision,
            "recall": recall,
            "bot_gave_value": bot_gave_value,
            "key_had_value": key_had_value,
            "counts": counts,
            "mistakes": mistakes,
        }
    return summary


def fmt_pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


# --------------------------------------------------------------------------
# Check 3: refusal
# --------------------------------------------------------------------------

def load_refusal_labels(path) -> dict:
    """Hand labels for bots that do not report refusals themselves: {id: True/False}."""
    if path is None:
        return {}
    items = json.loads((ROOT / path).read_text(encoding="utf-8"))
    labels = {}
    for item in items:
        labels[item["id"]] = item["refused"]
    return labels


def check_refused(output: dict, refusal_labels: dict):
    """Did the bot refuse? Hand labels win when given; otherwise the engine's own flag.

    The engine's flag is the model grading itself, so it is only trusted after it has
    been compared with hand labels (see 'flag agrees with hand labels' in the report).
    """
    if refusal_labels.get(output["id"]) is not None:
        return refusal_labels[output["id"]]
    return output.get("refused")                      # None = not measured


def summarise_refusals(rows: list[dict]) -> dict:
    """Correct refusals on unanswerable items, false refusals on answerable ones."""
    should_refuse = [r for r in rows if r["kb_answerable"] is False]
    should_answer = [r for r in rows if r["kb_answerable"] is True]
    summary = {}
    for name, group in [("correct_refusal", should_refuse), ("false_refusal", should_answer)]:
        measured = [r for r in group if r["refused"] is not None]
        refused_ids = [r["id"] for r in measured if r["refused"]]
        summary[name] = {
            "rate": len(refused_ids) / len(measured) if measured else None,
            "refused": len(refused_ids),
            "measured": len(measured),
            "of": len(group),
            "ids": refused_ids if name == "false_refusal" else
                   [r["id"] for r in measured if not r["refused"]],   # unanswerable but NOT refused
        }
    return summary


# --------------------------------------------------------------------------
# Check 4: script match
# --------------------------------------------------------------------------

DEVANAGARI_LETTER = re.compile(r"[ऀ-ॿ]")
LATIN_LETTER = re.compile(r"[A-Za-z]")


def reply_script(text: str) -> str:
    """'devanagari' if most letters are Devanagari, else 'latin'."""
    deva = len(DEVANAGARI_LETTER.findall(text))
    latin = len(LATIN_LETTER.findall(text))
    return "devanagari" if deva > latin else "latin"


def check_script(label: dict, output: dict) -> bool:
    expected = label["expected_reply_script"]
    if expected == "either":                         # mixed-script customers: any script is fine
        return True
    return reply_script(output["reply"]) == expected


def summarise_script(rows: list[dict]) -> dict:
    """Script match per language group, so a failing group cannot hide inside the average."""
    summary = {}
    groups = ["en", "ne_deva", "ne_latin", "mixed", "ALL"]
    for g in groups:
        group = rows if g == "ALL" else [r for r in rows if r["lang_mode"] == g]
        ok = [r for r in group if r["script_ok"]]
        summary[g] = {
            "rate": len(ok) / len(group) if group else None,
            "ok": len(ok),
            "of": len(group),
            "failed_ids": [r["id"] for r in group if not r["script_ok"]],
        }
    return summary


# --------------------------------------------------------------------------
# Checks 5 and 6: latency, calls, tokens, cost
# --------------------------------------------------------------------------

# USD per 1M tokens: (input, cached input, output). Verify against the provider's pricing page before quoting.
PRICES = {
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1-nano": (0.10, 0.025, 0.40),
    "gpt-5-nano": (0.05, 0.005, 0.40),
    # cached-input price not known: charged at the full input price, so this is an upper bound
    "gpt-6-luna": (0.10, 0.10, 0.50),
    "mock": (0.0, 0.0, 0.0),
}


def call_cost(call: dict, model: str) -> float:
    """Tokens reported by the API x list price. Cached input (repeated prompt start) is cheaper."""
    if model not in PRICES:
        sys.exit(f"ERROR: no price for model '{model}'. Add it to PRICES in grade.py "
                 f"(input, cached input, output per 1M tokens) from the provider's pricing page.")
    price_in, price_cached, price_out = PRICES[model]
    cached = call.get("cached_input_tokens", 0)          # the baseline never records this, so 0
    uncached = call["input_tokens"] - cached
    return (uncached * price_in + cached * price_cached + call["output_tokens"] * price_out) / 1_000_000


def p95(values: list[float]) -> float:
    """Nearest-rank p95: sort, then take the value 95% of the way up (the 57th of 60)."""
    ordered = sorted(values)
    index = max(0, -(-95 * len(ordered) // 100) - 1)   # ceil(0.95 * n) - 1
    return ordered[index]


def summarise_cost(rows: list[dict]) -> dict:
    n = len(rows)
    per_step = {}
    total_cost = 0.0
    total_calls = 0
    for r in rows:
        for call in r["calls"]:
            step = call["step"]
            if step not in per_step:
                per_step[step] = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
            per_step[step]["calls"] += 1
            per_step[step]["input_tokens"] += call["input_tokens"]
            per_step[step]["output_tokens"] += call["output_tokens"]
            per_step[step]["cost_usd"] += call["cost_usd"]
            total_cost += call["cost_usd"]
            total_calls += 1
    latencies = [r["latency_s"] for r in rows]
    return {
        "calls_total": total_calls,
        "calls_per_message": total_calls / n,
        "meets_budget_2_calls": total_calls / n <= 2.0,
        "tokens_total": sum(s["input_tokens"] + s["output_tokens"] for s in per_step.values()),
        "cost_total_usd": total_cost,
        "cost_per_message_usd": total_cost / n,
        "per_step": per_step,
        "latency_mean_s": sum(latencies) / n,
        "latency_p95_s": p95(latencies),
    }


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Grade a bot's outputs against the answer key")
    ap.add_argument("--outputs", required=True, help="the bot's outputs .jsonl file")
    ap.add_argument("--labels", default="conversations.fixed.jsonl", help="the answer key .jsonl file")
    ap.add_argument("--refusal-labels", default=None,
                    help="hand labels for bots that do not report 'refused' (e.g. results/baseline_refusal_labels.json)")
    ap.add_argument("--model", default="gpt-4.1-mini",
                    help="price table to use if the outputs do not record their model")
    args = ap.parse_args()

    labels = load_jsonl(ROOT / args.labels)
    outputs = load_jsonl(ROOT / args.outputs)
    kb = load_kb()
    business_numbers = load_business_numbers()
    refusal_labels = load_refusal_labels(args.refusal_labels)

    pairs = match_by_id(labels, outputs)

    print(f"labels : {len(labels)} from {args.labels}")
    print(f"outputs: {len(outputs)} from {args.outputs}")
    print(f"kb docs: {len(kb)}")
    print(f"matched: {len(pairs)} pairs")

    # Part 2: one row of marks per message
    rows = []
    for label, output in pairs:
        calls = []
        for call in output.get("calls_detail", []):
            model = call.get("model") or output.get("model") or args.model
            calls.append({**call, "cost_usd": call_cost(call, model)})
        rows.append({
            "id": label["id"],
            "lang_mode": label["lang_mode"],
            "kb_answerable": label["kb_answerable"],
            "key_leads": label["expected_lead_fields"],
            "bot_leads": output["lead_fields"],
            "leads": check_leads(label, output),                                         # check 1
            "reply": output["reply"],
            "unsupported_numbers": check_numbers(label, output, kb, business_numbers),   # check 2
            "refused": check_refused(output, refusal_labels),                            # check 3
            "refused_flag": output.get("refused"),           # what the engine said about itself (None for baseline)
            "reply_script": reply_script(output["reply"]),
            "script_ok": check_script(label, output),                                    # check 4
            "latency_s": output["latency_s"],                                            # check 5
            "calls": calls,                                                              # check 6
        })

    # Part 3: report
    leads = summarise_leads(rows)
    print()
    print("LEAD FIELDS")
    for field in LEAD_FIELDS:
        s = leads[field]
        print(f"  {field:<17} precision {fmt_pct(s['precision']):>4} ({s['counts']['correct']}/{s['bot_gave_value']})"
              f"   recall {fmt_pct(s['recall']):>4} ({s['counts']['correct']}/{s['key_had_value']})")
        for kind, ids in s["mistakes"].items():
            if ids:
                print(f"      {kind:<12}: {', '.join(ids)}")

    flagged = [r for r in rows if r["unsupported_numbers"]]
    print()
    print("GROUNDEDNESS (numbers only, checked by code)")
    print(f"  replies with a number not found in retrieved docs / message / history: "
          f"{len(flagged)}/{len(rows)}")
    for r in flagged:
        print(f"      {r['id']}: {', '.join(r['unsupported_numbers'])}")
    print("  (non-number claims are not checked automatically; see NOTES.md)")

    refusals = summarise_refusals(rows)
    print()
    print("REFUSALS")
    cr, fr = refusals["correct_refusal"], refusals["false_refusal"]
    if cr["measured"] == 0:
        print("  not measured: outputs have no 'refused' field and no --refusal-labels given")
    else:
        print(f"  correct refusal (unanswerable): {fmt_pct(cr['rate']):>4} ({cr['refused']}/{cr['measured']})"
              f"   did NOT refuse: {', '.join(cr['ids']) or '-'}")
        print(f"  false refusal   (answerable)  : {fmt_pct(fr['rate']):>4} ({fr['refused']}/{fr['measured']})"
              f"   refused: {', '.join(fr['ids']) or '-'}")
    both = [r for r in rows if r["kb_answerable"] is not None and r["refused_flag"] is not None
            and r["id"] in refusal_labels and refusal_labels[r["id"]] is not None]
    if both:
        disagree = [r["id"] for r in both if bool(r["refused_flag"]) != refusal_labels[r["id"]]]
        refusals["flag_vs_hand_labels"] = {"agree": len(both) - len(disagree), "of": len(both),
                                           "disagree_ids": disagree}
        print(f"  engine's own 'refused' flag agrees with hand labels: {len(both) - len(disagree)}/{len(both)}"
              f"   disagree: {', '.join(disagree) or '-'}")

    script = summarise_script(rows)
    print()
    print("SCRIPT MATCH")
    for g, s in script.items():
        fails = f"   failed: {', '.join(s['failed_ids'])}" if s["failed_ids"] else ""
        print(f"  {g:<9} {fmt_pct(s['rate']):>4} ({s['ok']}/{s['of']}){fails}")

    cost = summarise_cost(rows)
    print()
    print("CALLS, LATENCY, COST")
    budget = "OK" if cost["meets_budget_2_calls"] else "OVER BUDGET"
    print(f"  calls     : {cost['calls_total']} total, {cost['calls_per_message']:.2f} per message  "
          f"(limit 2.0: {budget})")
    print(f"  latency   : mean {cost['latency_mean_s']:.2f}s, p95 {cost['latency_p95_s']:.2f}s")
    print(f"  tokens    : {cost['tokens_total']} total, {cost['tokens_total'] / len(rows):.0f} per message")
    print(f"  cost      : ${cost['cost_total_usd']:.4f} total, ${cost['cost_per_message_usd']:.5f} per message")
    print("  per step  :")
    for step, s in sorted(cost["per_step"].items(), key=lambda kv: -kv[1]["cost_usd"]):
        share = s["cost_usd"] / cost["cost_total_usd"] if cost["cost_total_usd"] else 0
        print(f"      {step:<12} {s['calls']:>3} calls  in {s['input_tokens']:>6}  out {s['output_tokens']:>5}"
              f"  ${s['cost_usd']:.4f}  ({share * 100:.0f}%)")

    # Part 4: save, so the numbers can be committed and re-checked
    stem = Path(args.outputs).stem.replace("_outputs", "")
    labels_tag = Path(args.labels).stem.replace("conversations", "labels").replace(".", "_")
    summary_path = ROOT / "results" / f"{stem}_grades_{labels_tag}.json"
    rows_path = ROOT / "results" / f"{stem}_grades_{labels_tag}.jsonl"
    summary = {
        "outputs": args.outputs,
        "labels": args.labels,
        "refusal_labels": args.refusal_labels,
        "leads": leads,
        "groundedness_numbers": {
            "flagged": len(flagged),
            "of": len(rows),
            "flagged_ids": {r["id"]: r["unsupported_numbers"] for r in flagged},
        },
        "refusals": refusals,
        "script_match": script,
        "calls_latency_cost": cost,
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(rows_path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print()
    print(f"wrote {summary_path.relative_to(ROOT)}")
    print(f"wrote {rows_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
