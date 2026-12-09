import json
import re
from pathlib import Path

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# The gym's own numbers are never a customer's lead (they appear in the KB and in bot turns).
_PROFILE = json.loads((Path(__file__).parent / "business_profile.json").read_text(encoding="utf-8"))
BUSINESS_NUMBERS = set()
for _number in _PROFILE["business_contact_numbers"]:
    BUSINESS_NUMBERS.add(re.sub(r"\D", "", _number))


def normalise_phone(text: str) -> str:
    """Turn any phone-looking text into plain ASCII digits."""
    text = text.translate(DEVANAGARI_DIGITS)
    text = re.sub(r"\D", "", text)
    return text


def is_valid_phone(digits: str) -> bool:
    """Rules from business_profile.json: mobile 97/98 + 8 digits, landline 01 + 7 digits."""
    if digits in BUSINESS_NUMBERS:              # the gym's own number is not a lead
        return False
    elif re.fullmatch(r"9[78]\d{8}", digits):    # mobile
        return True
    elif re.fullmatch(r"01\d{7}", digits):       # Kathmandu landline
        return True
    else:
        return False


if __name__ == "__main__":
    print(normalise_phone("98-41-22-33-44"))
    print(normalise_phone("९८४१२३४५६७"))
    print(normalise_phone("98 41 22 33 44"))
    print(normalise_phone("📞9841223344"))
    print(is_valid_phone("9841223344"), is_valid_phone("9801122334"), is_valid_phone("7781920334"))
