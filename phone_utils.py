import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalise_phone(text: str) -> str:
    """Turn any phone-looking text into plain ASCII digits."""
    text = text.translate(DEVANAGARI_DIGITS)   
    text = re.sub(r"\D","", text)   
    return text


if __name__ == "__main__":
    print(normalise_phone("98-41-22-33-44"))
    print(normalise_phone("९८४१२३४५६७"))
    print(normalise_phone("98 41 22 33 44"))
    print(normalise_phone("📞9841223344"))