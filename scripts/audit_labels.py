"""Audit the hand-written labels in conversations.jsonl against the KB and business rules."""

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent          # scripts/ -> project root
CONVERSATIONS = ROOT / "conversations.jsonl"


def load_records() -> list[dict]:   
    records=[]
    lines = open(CONVERSATIONS, encoding="utf-8").readlines()
    for line in lines:
        rec=json.loads(line)
        records.append(rec)
    return records
   
    


def main() -> None:
    records = load_records()
    print("records:", len(records))

    n_true = 0
    n_false = 0
    n_null = 0
    for rec in records:
        if rec["kb_answerable"] is True:
            n_true += 1
        elif rec["kb_answerable"] is False:
            n_false += 1
        elif rec["kb_answerable"] is None:
            n_null += 1
    print("answerable true/false/null:", n_true, n_false, n_null)

    count_lead=0
    for rec in records:
        if any(v is not None for v in rec["expected_lead_fields"].values()):
            count_lead +=1
    print("Records with a lead field:",count_lead)


if __name__ == "__main__":
    main()