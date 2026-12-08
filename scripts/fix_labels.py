import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "conversations.jsonl"
TARGET = ROOT / "conversations.fixed.jsonl"

FIXES = {
    "c041": {
        "reason": "Plus monthly price is 5,200 in 04-membership-pricing.md, label said 4,500",
        "changes": {
            "reference_answer": "Monthly: Basic NPR 3,500, Plus NPR 5,200, Premium NPR 8,500. Registration fee NPR 1,000 one time, waived on 12-month plans.",
        },
    },

    "c030":{
        "reason":"No information available in the KB for account-specific question; label invented '42 days left' and marked it answerable",
        "changes": {
            "kb_answerable": False,
            "reference_answer": None,
        },
    },

    "c009":{
            "reason": "order id was being placed as phone number",
            "changes":{
                "expected_lead_fields": {
                    "name": None, "phone": None, "preferred_branch": None
                    }
        },
    },

    "c016":{
            "reason": "Information comes from two of the kb docs but only one document is mentioned as reference.",
            "changes": {"kb_doc_ids": ["24-referral-corporate.md", "04-membership-pricing.md"]},
        },

    "c059":{
            "reason": "Claims 'All five days of Dashain closed'",
            "changes": {"reference_answer":"Yes, all branches close on the first day of Dashain. On other public holidays branches run Sunday hours: Thamel 07:00–19:00, Jhamsikhel 08:00–18:00, and Baluwatar is closed." },
        },
}





def main() -> None:
    records = [json.loads(line) for line in open(SOURCE, encoding="utf-8") if line.strip()]

    for rec in records:
        if rec["id"] in FIXES:                                 
            fix = FIXES[rec["id"]]
            print(rec["id"], "-", fix["reason"])
            for field, new_value in fix["changes"].items():
                print("    ", field, ":", rec[field], "->", new_value)
                rec[field] = new_value

    with open(TARGET, "w", encoding="utf-8", newline="\n") as out:
        for rec in records:
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("wrote", len(records), "records to", TARGET)           


if __name__ == "__main__":
    main()