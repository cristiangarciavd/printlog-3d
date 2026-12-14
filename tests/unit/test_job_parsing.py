"""Job modal input parsing (spec §5 *Printed date*, *Grams warning*, §7 *UI helpers*).

AC-PRS-02 (grams), AC-PRS-05, AC-PRS-06, AC-PRS-08; D22 (date only, stored as local 00:00).
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from printlog.ui import messages
from printlog.ui.parsing import (
    PrintedAtParseError,
    grams_helper,
    grams_hint,
    minutes_helper,
    parse_decimal,
    parse_printed_date,
)

MENDOZA = "America/Argentina/Mendoza"
SANTIAGO = "America/Santiago"  # DST starts at 00:00 local (2026-09-06 00:00 -> 01:00)
TOKYO = "Asia/Tokyo"


@pytest.mark.parametrize(
    ("date_text", "expected"),
    [
        ("05/12/2026", date(2026, 12, 5)),
        ("5/1/2026", date(2026, 1, 5)),
        (" 05/12/2026 ", date(2026, 12, 5)),
        ("29/02/2028", date(2028, 2, 29)),
        ("31/12/9999", date(9999, 12, 31)),
    ],
)
def test_parse_printed_date_valid_is_local_midnight(date_text, expected):
    value = parse_printed_date(date_text, MENDOZA)
    assert value.date() == expected
    assert (value.hour, value.minute, value.second, value.microsecond) == (0, 0, 0, 0)
    assert value.utcoffset() == timedelta(hours=-3)
    assert value.fold == 0


def test_parse_printed_date_converts_to_utc():
    # D22: 14/12/2026 in Mendoza is stored as 2026-12-14T03:00Z.
    value = parse_printed_date("14/12/2026", MENDOZA)
    assert value.astimezone(UTC) == datetime(2026, 12, 14, 3, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "date_text",
    ["31/02/2026", "29/02/2027", "２７/01/2026", "", "  ", "2026-12-05", "05/12/26", "00/01/2026",
     "05/13/2026", "05/12/0000", "05.12.2026", "005/12/2026", "05/12/2026 10:30"],
)
def test_invalid_date(date_text):
    # AC-PRS-08
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_date(date_text, MENDOZA)
    assert info.value.message == messages.INVALID_DATE


def test_midnight_in_a_dst_gap_keeps_the_date():
    # 2026-09-06 00:00 does not exist in Santiago; fold=0 uses the offset before the gap.
    value = parse_printed_date("06/09/2026", SANTIAGO)
    assert value.fold == 0
    assert value.date() == date(2026, 9, 6)
    assert value.utcoffset() == timedelta(hours=-4)
    assert value.astimezone(UTC).astimezone(value.tzinfo).date() == date(2026, 9, 6)


def test_conversion_error_is_the_date_message():
    # 01/01/0001 00:00 at UTC+9 falls before `datetime.min` in UTC.
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_date("01/01/0001", TOKYO)
    assert info.value.message == messages.INVALID_DATE


@pytest.mark.parametrize(
    ("text", "helper"),
    [
        ("27,2", "= 27,2 g"),
        ("27,19", "= 27,2 g"),
        ("1.234", "= 1.234,0 g"),
        ("0.850", "= 850,0 g"),
        ("1234", "= 1.234,0 g"),
        ("27.32", ""),
        ("", ""),
        ("0", ""),
        ("-5", ""),
        ("abc", ""),
    ],
)
def test_grams_helper(text, helper):
    assert grams_helper(text) == helper


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("1.234", "¿Quisiste decir 1,234?"),
        (" 0.850 ", "¿Quisiste decir 0,850?"),
        ("12.345", "¿Quisiste decir 12,345?"),
        ("1234", ""),
        ("1.234,5", ""),
        ("1.234.567", ""),
        ("27,2", ""),
        ("1234.567", ""),
        ("１.234", ""),
    ],
)
def test_grams_hint(text, hint):
    # AC-PRS-05
    assert grams_hint(text) == hint


def test_grams_dot_decimal_is_a_parse_error():
    # AC-PRS-02 (grams)
    with pytest.raises(ValueError) as info:
        parse_decimal("27.32")
    assert str(info.value) == messages.DECIMAL_COMMA


@pytest.mark.parametrize(
    ("text", "helper"),
    [("135", "= 2 h 15 min"), ("45", "= 45 min"), ("120", "= 2 h"), ("0", ""), ("-5", ""),
     ("abc", ""), ("1,5", ""), ("", "")],
)
def test_minutes_helper(text, helper):
    # AC-PRS-06
    assert minutes_helper(text) == helper
