import pytest
from app.core.money import toman_to_rial, format_toman
from app.db.seed import DEFAULTS


def test_toman_to_rial():
    assert toman_to_rial(179000) == 1790000


def test_toman_to_rial_rejects_bad_input():
    with pytest.raises(ValueError):
        toman_to_rial(-1)
    with pytest.raises(ValueError):
        toman_to_rial(1.5)  # type: ignore


def test_format_toman():
    assert format_toman(80000) == "80,000 تومان"


def test_default_prices_exact():
    assert dict(DEFAULTS)[100] == 439000 and len(DEFAULTS) == 10
