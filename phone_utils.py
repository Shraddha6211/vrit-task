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


# Digit words customers use when they spell a number out (romanized Nepali/Hindi, English, Devanagari).
NUMBER_WORDS = {
    "sunya": "0", "shunya": "0", "sunna": "0", "zero": "0", "शून्य": "0",
    "ek": "1", "one": "1", "एक": "1",
    "dui": "2", "do": "2", "two": "2", "दुई": "2",
    "tin": "3", "teen": "3", "three": "3", "तीन": "3",
    "char": "4", "chaar": "4", "four": "4", "चार": "4",
    "panch": "5", "paanch": "5", "five": "5", "पाँच": "5", "पांच": "5",
    "chha": "6", "chhah": "6", "six": "6", "छ": "6",
    "sat": "7", "saat": "7", "seven": "7", "सात": "7",
    "aath": "8", "ath": "8", "eight": "8", "आठ": "8",
    "nau": "9", "nine": "9", "नौ": "9",
}


def words_to_phone(text: str) -> str | None:
    """Find a phone number spelled out in words: 'nau aath char ek ...' -> '9841...'.

    Only a run of 7+ number words in a row counts, so everyday words that are also
    number words ('do', 'ek', 'cha') cannot trigger it on their own.
    """
    tokens = re.findall(r"[a-z]+|[ऀ-ॿ]+", text.lower())
    run = ""
    for token in tokens + ["<end>"]:
        if token in NUMBER_WORDS:
            run += NUMBER_WORDS[token]
            continue
        if len(run) >= 7 and is_valid_phone(run):
            return run
        run = ""
    return None


if __name__ == "__main__":
    print(words_to_phone("mero number nau aath char ek do teen char panch chha sat ho"))
    print(normalise_phone("98-41-22-33-44"))
    print(normalise_phone("९८४१२३४५६७"))
    print(normalise_phone("98 41 22 33 44"))
    print(normalise_phone("📞9841223344"))
    print(is_valid_phone("9841223344"), is_valid_phone("9801122334"), is_valid_phone("7781920334"))
