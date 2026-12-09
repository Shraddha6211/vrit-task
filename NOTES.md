# NOTES

**Eval, one command:** `python run_eval.py` re-grades every committed run and prints the table below (free, no API key). `python run_eval.py --run gpt-6-luna` runs the engine on all 60 messages first, then grades it with the same harness.

## Result

All columns use the same harness and the corrected labels. Refusal rates come from hand labels.

| | baseline | gpt-4.1-mini | gpt-5-nano | **gpt-6-luna** |
|---|---|---|---|---|
| Phone precision / recall | 50% / 57% | 100% / 100% | 100% / 100% | **100% / 100%** |
| Name / branch recall | 86% / 86% | 100% / 100% | 100% / 100% | **100% / 100%** |
| Replies with a number not in cited docs | 2/60 | 0/60 | 2/60 | **0/60** |
| Correct refusal / false refusal | 50% / 5% | 79% / 0% | 93% / 12% | **93% / 0%** |
| Script match, all / romanized | 73% / 0% | 100% / 100% | 100% / 100% | **100% / 100%** |
| Calls per message | 4.17 | 1.03 | 1.05 | **1.05** |
| Latency mean / p95 | 6.13 / 10.10s | 2.15 / 2.60s | 1.59 / 2.34s | **1.74 / 2.54s** |
| Cost, 60 messages | $0.053 | $0.040 | $0.005 | **≤ $0.031** |

I ship **gpt-6-luna**. It matches or beats mini on every row and is cheaper and faster, but the gap is 1–2 items, which is within noise at this size. Nano is 8× cheaper but refused 5 answerable questions and told a customer that Thamel has a sauna. There is no one-off indexing.

## Decisions

I measured the baseline before changing it. It invented prices (c001: 7,000; the KB says 8,500) because its 800-character chunks cut the price table. All 15 romanized-Nepali replies came back in Devanagari. A separate translate call turned 05:00 into "evening" (c051).

**The engine makes one call.** The whole English KB (18 docs, about 4,000 tokens) sits in a fixed system prompt, and the model returns JSON with the reply, a refused flag, the cited docs and the name. Code checks the reply's script and that every number appears in the cited docs. If a check fails, one repair call is made, so a message never uses more than 2 calls. The fixed prompt start is cached (98% of luna's input).

**No retrieval.** At this KB size, retrieval can only give the model less, and it was the source of the baseline's wrong prices and of its Devanagari and romanized matching problems.

**English docs only.** The Nepali docs leave out facts.

**No translate step.** The model writes the reply in the customer's language directly.

## What I deliberately did not use a model for

| Job | How | Evidence |
|---|---|---|
| Phone | code: digits (incl. Devanagari, dashes, spaces) → 10 ASCII digits → 97/98 or 01 rule → not the gym's numbers | Code alone gets 7/7 phones right with 0 wrong; the baseline's model was 50% precise. The model misread a spelled-out number (c050 → `842123575`); a 10-word lookup table reads it correctly. |
| Branch | code: alias table | 14/14, no false captures (baseline 12/14) |
| Reply script | code: count Devanagari letters | 60/60 (baseline 44/60), with no detect or translate call |
| Number grounding | code, in the engine and the harness | invented numbers 2 → 0 |
| Name | model, kept only if it appears in the message | 7/7, none invented |

## Can you trust the numbers

**Labels were audited before metrics were built on them.** A script compared every number in each reference answer with the KB docs it cites, and checked every phone label against the business rules. It found these errors:
- c009 labels an order id (77…) as a phone.
- c030 is marked answerable, with an invented "42 days left".
- c041 gives Plus as 4,500 (the KB says 5,200).
- c059 contradicts the holiday rule.
- c016 is missing a cited doc.

The fixes are in `conversations.fixed.jsonl`, and the original file is kept. The harness grades either one. With the original labels, the baseline is penalised for correctly ignoring the order id (phone recall 50% instead of 57%) and for not inventing c030's answer.

**Phones are scored strictly** (10 ASCII digits, per the README). "Right number, wrong format" is reported separately.

**Groundedness covers numbers only.** Every number must appear in the cited docs, the message, the history or the business profile. A sum counts only when both of its different parts are written in the reply, so "8,500 + 500 = 9,000" passes and a bare invented 7,000 fails.

**Refusals are hand-labelled.** A reply counts as refused when it declined *and* invented nothing. I read the baseline's 14 unanswerable replies myself; an AI assistant drafted the remaining labels against the KB, and I checked every disputed item. The engine's own `refused` flag agreed with the hand labels on 51/54 (mini) and 53/54 (luna). Close, but not enough to grade with.

**Cost** is the tokens the API reports × the list price, per step. Luna's cached-input price is unknown, so I charged cached input at the full rate, and its cost is an upper bound.

## Where it breaks

- **Non-numeric claims aren't checked.** Luna adds the NPR 1,000 registration fee to a 12-month plan, where KB 04 waives it (c019). Every number in that reply is real, so it passes all checks.
- **"The desk will call you back" fires even when code rejected the phone** (c060: 1234567890). The model isn't told the code's verdict.
- **The engine was tuned on the same 60 messages it was graded on.** There's no held-out set, and with 14 unanswerable items, one item moves the refusal rate by 7 points.
- **Whole-KB prompting stops scaling** once the KB grows to tens of thousands of tokens.
- **GPT-5 and GPT-6 reject temperature 0**, so results vary from run to run.

## A requirement I think is wrong, and data issues

- **Script match can't see language.** Romanized Nepali and English are both Latin script, so an English reply to a romanized-Nepali customer passes.
- **`preferred_branch` is labelled whenever a branch is named.** That makes "is there parking at Thamel?" (c018) a Thamel lead, which inflates leads.
- **KB 03 contradicts itself.** It says the branches close on the first day of Dashain and that Ghatasthapana is a normal day, but Ghatasthapana *is* the first day. KB 25 gives Mon–Fri support hours; the business profile says Sun–Fri.

## With another week

1. A judge for non-numeric claims, validated against my hand labels before trusting it.
2. A held-out set of new messages, especially romanized spelling variants.
3. Pass the code's phone verdict into the prompt.
4. Retrieval for when the KB outgrows the prompt, measured by recall@k against the `kb_doc_ids` already in the labels.

## AI use

I used Claude as a tutor. I wrote the baseline instrumentation, the label audit and fixes, and the phone normaliser and validator. Because of time pressure, the assistant wrote most of `grade.py`, `engine.py` and `run_eval.py` at my request, after we designed each check in plain English together. I ran every experiment and reviewed the outputs.
