"""Money helpers. All stored prices are integer Toman; Rial is always derived."""


def toman_to_rial(toman: int) -> int:
    if not isinstance(toman, int) or toman < 0:
        raise ValueError("toman must be a non-negative integer")
    return toman * 10


def format_toman(toman: int) -> str:
    return f"{toman:,} تومان"
