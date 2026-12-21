from decimal import Decimal

import pytest

from ieqas.core.decimal_utils import format_decimal, percent, round_half_up, to_decimal, won_to_thousand


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("42.125", "42.13"),  # Python's round(42.125, 2) gives 42.12 (half-even): must not be used
        ("0.125", "0.13"),
        ("2.675", "2.68"),  # float 2.675 is 2.67499..., Decimal keeps the written value
        ("84.665", "84.67"),
        ("84.6649999", "84.66"),
        ("39.995", "40.00"),
        ("-1.005", "-1.01"),  # half away from zero, like Excel ROUND
        ("100", "100.00"),
    ],
)
def test_round_half_up_ties_go_up(value: str, expected: str) -> None:
    assert round_half_up(Decimal(value)) == Decimal(expected)
    assert str(round_half_up(Decimal(value))) == expected


def test_python_round_would_disagree() -> None:
    # Documents why round() is banned: banker's rounding on an exact binary tie.
    assert round(42.125, 2) == 42.12
    assert round_half_up(Decimal("42.125")) == Decimal("42.13")


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [
        (337, 800, "42.13"),  # 42.125 exactly
        (1, 800, "0.13"),  # 0.125 exactly
        (1, 3, "33.33"),
        (2, 3, "66.67"),
        (19, 50, "38.00"),
        (0, 7, "0.00"),
    ],
)
def test_percent(numerator: int, denominator: int, expected: str) -> None:
    assert percent(numerator, denominator) == Decimal(expected)


def test_percent_zero_denominator_is_none() -> None:
    assert percent(5, 0) is None


@pytest.mark.parametrize(
    ("won", "thousand"),
    [(20_000_999, 20_000), (999, 0), (1_000, 1), (3_640_000, 3_640), (0, 0), (-1_500, -1)],
)
def test_won_to_thousand_truncates(won: int, thousand: int) -> None:
    assert won_to_thousand(won) == thousand


def test_floats_are_rejected() -> None:
    with pytest.raises(TypeError):
        to_decimal(0.1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        percent(0.5, 2)  # type: ignore[arg-type]


def test_format_decimal() -> None:
    assert format_decimal(Decimal("80")) == "80"
    assert format_decimal(Decimal("6.50")) == "6.5"
    assert format_decimal(Decimal("3.5")) == "3.5"
    assert format_decimal(None) is None
