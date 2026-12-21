import re

_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC = "٠١٢٣٤٥٦٧٨٩"


def normalize_digits(value: str) -> str:
    """Convert Persian/Arabic digits to ASCII."""
    out = []
    for ch in value:
        if ch in _PERSIAN:
            out.append(str(_PERSIAN.index(ch)))
        elif ch in _ARABIC:
            out.append(str(_ARABIC.index(ch)))
        else:
            out.append(ch)
    return "".join(out)


def parse_card_number(value: str) -> str | None:
    """Return a clean 16-digit card number or None if invalid."""
    cleaned = re.sub(r"[\s-]", "", normalize_digits(value))
    return cleaned if re.fullmatch(r"\d{16}", cleaned) else None
