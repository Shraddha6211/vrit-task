# KB issues
nepali kb  files were not same as english files. they're shorter but english file has everything. so english can be considered as source. 
opening hours said, first day of dashian is closed but ghatasthapana is a normal day. But ghatasthapana is the first day.
contact hours don't match: kb/25-contact.md says landline is Monday to Friday 09:00-18:00, business_profile.json says escalation hours Sun-Fri 09:00-18:00.

# Baseline findings
original file ignored .env. made it load in the file.
fix size chunking caused the retriever to miss the actual price number so the model replaced it with a believable number. from id c002, kb was chunked at 800 character so price fell under chunk1 and since it is found by keyword overlap, it missed chunk 1 but returned the surrounding chunks.
c001 said premium was 7000 and c041 said 8000 (committed run). should be 8500. (an earlier run of c002 said 6000 - same message gives different answers each run, see below)
all romanized nepali was getting reply in devanagiri.
each msg takes ~7 seconds because of 4 calls being made.
provider calls: ~4 per msg, some used 5 as well
latency: ~7sec. 
cost by step: reply has higher input token than other so costs more.
- Measured (gpt-4.1-mini, 60 msgs): 4.17 calls/msg, latency mean 6.13s / p95 10.10s, total cost ~$0.053
- Cost by step: reply 64%, translate 16%, shorten 10%, extract 7%, detect_lang 2%
- Romanized Nepali: 15/15 replies came back in Devanagari (script match 0/15). Cause: baseline treats language (Nepali) as script (Devanagari) and translates into Devanagari.
- c027: devanagari question got an english reply.
- c051: translate step changed Baluwatar 05:00 (morning) into "साँझ ५:००" (evening) - a separate translation call can change facts.
- c016: reply said "Hello Dipesh ... at Baluwatar" but the extract step returned name and branch as null. two separate calls disagreed on the same message -> one call that returns reply + fields is better.
- Tokeniser bug: re \w+ splits Devanagari words at vowel signs (मासिक -> म, स, क). Retrieval found a gold doc for en 15/15, ne_deva 6/12, ne_latin 8/10, mixed 1/3.
- Regression check: after per-step instrumentation, mock token totals were identical -> behaviour unchanged.
- baseline output varies run to run (temperature 0.7); one 60-message run is a sample, not a fixed score.

# Label audit
Label audit: I checked the answer key with actual kb information and found that some answers in the answer key were mistake. wrong labels would make my eval harness to mark correct bot answers as wrong, so I audited labels before building metrics on them
I checked the numbers first because prices are costly thing to get wrong and checking number can be done with code saving model cost, to trust the numbers first in task. First I got 23 warnings because I checked for every number in the conversation, is it really in the relevant kb? 
that flagged devanagiri numbers as well, because they weren't converted to english. once I converted it, the flags dropped to 7. one of which includes 12hr and 24 hr time format issue.
leading zeros: 07 and 7 
real error was the price mistake in c041. and some were false alarm like c002 showed sum of 8500 and 500 as 9000, which was correct but didn't match the number. 
- README counts match (60 records, answerable 41/13/6, 21 with a lead field) - but matching counts don't prove labels are correct.
- Real errors: c041 (Plus 4,500 vs 5,200 in KB), c030 (invented "42 days left"; should be kb_answerable false), c009 (order id 7781920334 labelled as phone; starts with 77 so not a valid nepali mobile -> phone should be null), c059 (reference answer didn't match the KB holiday rule: closed on the first day of Dashain, Sunday hours on other public holidays)
- Citation gap: c016 (NPR 1,000 fee is in 04, label only cites 24)
- False alarms: c002/c028 (8,500 + 500 = 9,000), c019 (customer's own 60,000), c031 (4 pm = 16:00)
- fixed labels saved in conversations.fixed.jsonl (scripts/fix_labels.py). original file kept untouched so both can be graded.
- what the fixes changed: with original labels the c009 label error made correct behaviour look like a miss; fixing it moved baseline phone recall from 50% to 57%. c030 with the original label counted as a false refusal (bot was punished for not inventing "42 days left").
- reference_answer errors (c041, c059) don't change any score, because my harness checks replies against the KB, not against reference_answer.
- question about a requirement: README says preferred_branch is labelled when the customer names a branch they are asking about (c018 "is there car parking at Thamel?" -> Thamel). asking about parking doesn't mean they prefer that branch. I followed the rule but I think it inflates the lead.

# Measurement
Metric	Measured by	Why
Lead precision/recall per field	code	exact comparison with the label
Groundedness: numbers	code	find_numbers, compared against the docs the bot cited + customer message + history + gym's own numbers
Groundedness: other claims	not automated	needs meaning. a judge would need its own validation; not enough time. listed as first thing to add.
Refusal (own engine)	engine's refused flag, checked against my hand labels	the flag is the model grading itself so I don't trust it blindly
Refusal (baseline)	hand reading	free text, only 14 + 40 replies
Script match	code	counts Devanagari letters vs latin letters
Latency mean/p95	code	sort and pick
Cost per step	code	API-reported tokens × list price

- one command: python grade.py --outputs <file>. same grader for baseline and my engine so the comparison is fair. running the bot and grading it are separate (grading is free, can re-grade without paying again).
- it stops with an error if ids are missing/duplicated, so a partial run can't produce nice-looking numbers.
- phone scoring is strict (exact 10 ASCII digits, per README). "right number, wrong format" is counted separately so the score isn't misleading (baseline c010 98-41-22-33-44, c022 devanagari digits).
- precision = correct / times bot gave a value. recall = correct / times key had a value. a wrong phone is worse than a missing one so I look at precision first.
- p95 = sort the 60 latencies, take the 57th. 1 in 20 customers waits at least this long. mean hides it.
- refusal: correct refusal measured on the 14 kb_answerable=false items, false refusal on the 40 answerable ones (a bot that says "I don't know" to everything would score 100% on refusal otherwise). 6 small talk items left out.
- baseline refusal labels: I hand-read the 14 unanswerable replies. rule: refused = said "I don't know" AND invented nothing. the 40 answerable ones were labelled by the AI assistant against the KB and I checked them (labelled_by field in results/baseline_refusal_labels.json). c030 and c055 were borderline, I marked them refused.
- numeric groundedness: first version flagged correct sums (8,500 + 500 = 9,000). fix: a number is allowed if it is the sum of two DIFFERENT grounded numbers written in the same reply. a bare invented 7,000 is still caught (3,500 + 3,500 not allowed). limitation: only sums of two numbers.
- checked lenient (whole retrieved doc) vs strict (only the 800-char chunk) for the baseline: both flag the same replies, so being lenient hides nothing.
- cost: I don't own the API key so I can't see the bill. cost = tokens the API reports in every response × public price list (prices checked on openai pricing page, date: ____). this is better than the bill anyway: per step, per message, and anyone can recompute it from the committed files. cached input tokens are priced at the cached rate.
- baseline graded: phone precision 50% (c050 wrong number, c060 invented), invented prices in 2/60 (c001, c041), correct refusal 50% (7/14), false refusal 5% (c034 "no info" about protein powder but kb 19 says we don't sell it, c035 yoga time is in kb 10), script match romanized 0/15.

# New engine
idea: one model call per message with the whole english KB in the prompt, returning JSON. code does the exact work (phone, branch, script, number check), the model does what needs understanding (reply, name, refusing).
- whole KB, no retrieval: english KB is 18 docs, ~4,000 tokens. baseline's wrong answers came from retrieval (chunking cut the price table, devanagari/romanized words didn't match). putting the whole KB in removes that for all 3 languages at once.
- english docs only: nepali docs are subsets and miss facts. one source = no contradictions, fewer tokens.
- reply written directly in the customer's language and script, no translate call (that's what turned 05:00 into evening).
- script decided by code (count devanagari letters in the message) and told to the model. romanized nepali -> reply in romanized nepali with latin letters.
- phone by code: digit runs -> normalise_phone -> is_valid_phone (97/98 + 8 digits, or 01 + 7 digits, not the gym's own numbers). order id c009 rejected (starts with 77), c060 1234567890 rejected, c040 gym's number in history ignored.
- phone in words (c050 "nau aath char ek ..."): first the model read it. it got it WRONG (842123575). replaced with a 10-word lookup table in code that only triggers on 7+ number words in a row. so: measured the model failing, then did it without a model.
- branch by code: alias table (thamel/थमेल/ठमेल etc), only if exactly one branch is named.
- name by model, but kept only if the name is really written in the message (guard against invented names).
- code checks the reply: right script? every number in the cited docs? if not, ONE repair call telling it what's wrong. so max 2 calls per message.
- temperature 0 so answers are repeatable.
- same KB text at the start of every prompt -> openai caches it, cached input is 75% cheaper.
- the engine only reads id, history and message. it never sees the labels.

engine v1 (gpt-4.1-mini) vs baseline, same harness, fixed labels:
Metric	Baseline	Engine v1
Phone precision / recall	50% / 57%	100% / 86%
Name recall	86%	100%
Branch recall	86%	100%
Invented numbers	2	0 (1 false alarm: support hours from business profile, fixed)
Correct refusal	50%	86% (self reported flag, see below)
Script match romanized	0%	100%
Script match all	73%	100%
Calls per message	4.17 (over limit)	1.05
Latency mean / p95	6.13s / 10.10s	2.18s / 3.04s
Cost	$0.053	$0.046 (87% of input tokens cached)

- phone and branch with no model: 100% precision. without calling the model at all (mock run) code already got 6/7 phones and 14/14 branches right.
- cost only 13% lower because every prompt carries the whole KB (~4,400 tokens vs ~1,000 for baseline reply step). if caching missed it would be ~$0.11, more than baseline. trying gpt-4.1-nano for the real cost cut.
- v1 failures I looked at one by one:
  - c050 phone in words, model decoded wrong -> moved to code (above)
  - c007 flagged 9, 18 -> false alarm, support hours from business profile are in the prompt. allowed now in engine and harness.
  - c033 "no dashain offer", c054 "we have wifi" -> invented. kb says nothing about either.
  - c024 flag said refused but reply also claimed "we don't have a weight loss package" (kb silent). c027 flag said refused but the reply correctly answered "no instalments". so the refused flag disagreed with my rule on 2 of 54 -> harness now uses hand labels when given and prints how often the engine's flag agrees.
- v2 changes (general rules, not fixes for single messages): only say something doesn't exist if the kb says so, refused=true only if the question wasn't answered, never mention "the knowledge base" to customers, if a customer gives name/phone or wants to join say the desk will call back (kb 07 says so).
- honest limit: I changed the prompt after looking at failures in the same 60 messages I grade on. no held-out set. with more time I would write new test messages the prompt has never seen.

# Model comparison (engine v2, same prompt, only the model changes)
gpt-4.1-nano is deprecated so I used gpt-5-nano. that means mini -> nano changes size AND generation (4.1 -> 5, a reasoning model with no temperature 0). then I also tried gpt-6-luna.
one command: python run_eval.py (grades all committed runs, free, prints this table)

Metric	baseline	4.1-mini	5-nano	6-luna
phone precision / recall	50% / 57%	100% / 100%	100% / 100%	100% / 100%
name / branch recall	86% / 86%	100% / 100%	100% / 100%	100% / 100%
replies with unsupported number	2/60	0/60	2/60 (right numbers, wrong doc cited)	0/60
correct refusal	50%	79%	93%	93%
false refusal	5%	0%	12% (5/40)	0%
script match all / romanized	73% / 0%	100% / 100%	100% / 100%	100% / 100%
calls per message	4.17	1.03	1.05	1.05
latency mean / p95	6.13s / 10.10s	2.15s / 2.60s	1.59s / 2.34s	1.74s / 2.54s
cost 60 messages	$0.053	$0.040	$0.005	<= $0.031
refused flag agrees with hand labels	-	51/54	49/54	53/54

- refusal numbers use hand labels (results/*_refusal_labels.json), not the engine's own flag. same rule for every bot: refused = declined AND invented nothing.
- c060: mini and luna both promised "the desk will call back" on the invalid number 1234567890. code correctly saved no phone, but prompt rule 7 doesn't know that. labelled not refused for both (same rule). fix: tell the model whether code accepted the phone.
- wrong facts I found by reading (the harness can't see these):
  - mini: c024 "we don't have a weight loss package", c033 "no dashain offer" (kb silent on both)
  - nano: c025 "Thamel has a sauna" (kb 19: Thamel No), c028 Jhamsikhel premium 8,500 "same at all branches" (forgot +500), garbled nepali ("matra matra matra"), says "knowledge base" to customers, wrong support days. 5 false refusals (c019, c027, c035, c056, c059 all answerable).
  - luna: c019 adds NPR 1,000 registration fee to a 12 month plan, but kb 04 says it is waived on 12 month plans. all numbers are real kb numbers so the number check passes - it's a logic error. c059 says first day of dashain is ghatasthapana (kb 03 contradicts itself here).
- gpt-5 and gpt-6 reject temperature 0. lowest reasoning setting is "minimal" on gpt-5 and "none" on gpt-6 - the 3 message test caught that before a full run. reasoning tokens were 0 in both runs.
- luna price: $0.10 in / $0.50 out per 1M. cached input price unknown so I charged cached tokens at full price -> $0.031 is an upper bound (98% of its input was cached).
- decision: gpt-6-luna. it matches or beats mini on every measured row, ~23% cheaper, faster. but the gap is 1-2 items out of 14/60, which is within noise for a set this small. nano is 8x cheaper but turns away answerable questions and gets facts wrong - a wrong sauna answer costs the gym more than 3.5 cents.
- I tried 3 models on the same 60 messages and picked the best, so the winner's score is a bit optimistic.

# If I had more time
- retrieval once the KB is too big to send in full (tens of thousands of tokens): hybrid keyword + multilingual embeddings, measured with recall@k against kb_doc_ids that are already in the labels, especially for romanized and devanagari questions. at 18 docs retrieval can only give the model less, so it would lower cost at scale, not raise quality now.
- a judge for non-number claims (like the sauna or wifi kind of mistake), validated against my hand labels before trusting it.
- held-out test messages.

# AI use
I used an AI assistant (Claude) as a tutor. It pointed out several issues, which I verified against the KB myself. I wrote the label audit (scripts/audit_labels.py), the label fixes (scripts/fix_labels.py), normalise_phone, is_valid_phone and the baseline per-step instrumentation. Because of time, the assistant wrote most of grade.py and engine.py at my request; I designed the checks with it in plain English first, ran everything myself, reviewed the outputs and can explain every part.
