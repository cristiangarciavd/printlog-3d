"""es-AR numeric parsing and helpers (spec §5 *Numeric input*, §7 *Formatting & parsing*).

AC-PRS-01, AC-PRS-03, AC-PRS-09, plus the edge rows of #26.
"""

import sys
from decimal import Decimal

import pytest

from printlog.ui import messages
from printlog.ui import parsing as parsing_module
from printlog.ui.parsing import (
    NumberParseError,
    money_helper,
    parse_decimal,
    parse_int,
    watts_helper,
)

DOT = messages.DECIMAL_COMMA
GENERIC = messages.INVALID_NUMBER

# Input, parse_decimal() result, parse_int() result (a value or a message).
REFERENCE_TABLE = [
    ("20000", Decimal("20000"), 20000),
    ("20.000", Decimal("20000"), 20000),
    ("1.500,5", Decimal("1500.5"), GENERIC),
    ("27,2", Decimal("27.2"), GENERIC),
    (" 27,32 ", Decimal("27.32"), GENERIC),
    ("0,01", Decimal("0.01"), GENERIC),
    ("-5", Decimal("-5"), -5),
    ("27.32", DOT, DOT),
    ("27.3", DOT, DOT),
    ("1.5", DOT, DOT),
    ("20.00", DOT, DOT),
    ("1.5000", DOT, DOT),
    ("1,2,3", GENERIC, GENERIC),
    (",5", GENERIC, GENERIC),
    ("$ 100", GENERIC, GENERIC),
    ("abc", GENERIC, GENERIC),
    ("", GENERIC, GENERIC),
    ("２７", GENERIC, GENERIC),  # fullwidth 27
]

EDGE_ROWS = [
    ("1.500,5.2", DOT, DOT),
    ("27,", GENERIC, GENERIC),
    ("--5", GENERIC, GENERIC),
    ("+5", GENERIC, GENERIC),
    ("- 5", GENERIC, GENERIC),
    ("-", GENERIC, GENERIC),
    ("-27.3", DOT, DOT),
    ("007", Decimal("7"), 7),
    ("0.850", Decimal("850"), 850),
    ("   ", GENERIC, GENERIC),
    ("27.3x", GENERIC, GENERIC),
    ("1.5a", GENERIC, GENERIC),
    ("20000\n", Decimal("20000"), 20000),  # trimmed
    ("1\n", Decimal("1"), 1),
    ("1.000.000,25", Decimal("1000000.25"), GENERIC),
    ("1.000.00", DOT, DOT),
]


def _check(function, text, expected):
    if isinstance(expected, str):
        with pytest.raises(NumberParseError) as info:
            function(text)
        assert info.value.message == expected
        assert str(info.value) == expected
    else:
        result = function(text)
        assert result == expected
        assert type(result) is type(expected)


@pytest.mark.parametrize("text, decimal, integer", REFERENCE_TABLE + EDGE_ROWS)
def test_parse_decimal(text, decimal, integer):
    # AC-PRS-01, AC-PRS-03, AC-PRS-09
    _check(parse_decimal, text, decimal)


@pytest.mark.parametrize("text, decimal, integer", REFERENCE_TABLE + EDGE_ROWS)
def test_parse_int(text, decimal, integer):
    _check(parse_int, text, integer)


def test_parse_int_rejects_comma_with_valid_grouping():
    for text in ("1.500,5", "27,2"):
        with pytest.raises(NumberParseError, match=GENERIC):
            parse_int(text)


def test_parse_error_is_a_value_error():
    assert issubclass(NumberParseError, ValueError)


@pytest.mark.parametrize("function", [parse_decimal, parse_int])
def test_very_long_input_never_raises_another_exception(function):
    text = "9" * 5000
    assert len(text) > sys.get_int_max_str_digits()
    try:
        result = function(text)
    except NumberParseError as exc:
        assert exc.message == GENERIC
    else:
        assert isinstance(result, Decimal | int)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("20.000", "= $ 20.000"),
        ("1.500,5", "= $ 1.501"),
        ("0,3", "= $ 1"),
        ("0", "= $ 0"),
        ("100", "= $ 100"),
        ("3.000.000", "= $ 3.000.000"),  # above the schema maximum: still shown
        ("-5", ""),
        ("-0,5", ""),
        ("27.32", ""),
        ("abc", ""),
        ("", ""),
        ("9" * 5000, ""),
    ],
)
def test_money_helper(text, expected):
    assert money_helper(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.500", "= 1.500 W"),
        ("150", "= 150 W"),
        ("0", "= 0 W"),
        ("6000", "= 6.000 W"),
        ("-5", ""),
        ("1,5", ""),
        ("1.5", ""),
        ("", ""),
        ("9" * 5000, ""),
    ],
)
def test_watts_helper(text, expected):
    assert watts_helper(text) == expected


def test_parsing_does_not_import_nicegui():
    # Module object imported at collection time: `User` tests pop `printlog.ui.*`.
    with open(parsing_module.__file__, encoding="utf-8") as source:
        assert "nicegui" not in source.read()
