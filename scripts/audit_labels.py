"""Audit the hand-written labels in conversations.jsonl against the KB and business rules."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent          # scripts/ -> project root
CONVERSATIONS = ROOT / "conversations.jsonl"
KB_DIR = ROOT/"kb"

def load_records() -> list[dict]:   
    records=[]
    lines = open(CONVERSATIONS, encoding="utf-8").readlines()
    for line in lines:
        rec=json.loads(line)
        records.append(rec)
    return records

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
 
def find_numbers(text: str) -> list[str]:
    """Every number in the text, as plain ASCII digits: 'रु. ३,५००' -> ['3500'], '07:00' -> ['7', '0']."""
    text = text.translate(DEVANAGARI_DIGITS)    
    numbers = []
    for raw in re.findall(r"\d[\d,]*", text):
        cleaned = raw.strip(",").replace(",", "")
        numbers.append(str(int(cleaned)))         
    return numbers

def check_reference_numbers(records: list[dict]) -> None:
    """Warn when a number in a reference answer does not appear in the KB docs it cites."""
    for rec in records:
        answer = rec["reference_answer"]
        if answer is None:
            continue                                  
        kb_numbers = []
        for doc_id in rec["kb_doc_ids"]:
            doc_text = (KB_DIR / doc_id).read_text(encoding="utf-8")
            kb_numbers = kb_numbers + find_numbers(doc_text)     

        for n in find_numbers(answer):                     
            if n not in kb_numbers:                        
                print("WARNING", rec["id"], "number", n, "not found in", rec["kb_doc_ids"])


def is_valid_phone(digits: str) -> bool:   
    if digits== "9801122334":
        return False
    elif digits == "014512300":
        return False
    elif re.fullmatch(r"9[78]\d{8}",digits):
        return True
    elif re.fullmatch(r"01\d{7}",digits):
        return True
    else:
        return False

def check_phone_labels(records: list[dict])-> None:
    for rec in records:
        phone_label= rec["expected_lead_fields"]["phone"]
        
        if phone_label is not None and not is_valid_phone(phone_label):
            print("Warning", rec["id"], rec["expected_lead_fields"]["phone"])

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

    check_reference_numbers(records)
    check_phone_labels(records)


if __name__ == "__main__":
    main()