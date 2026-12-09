"""Job modal input parsing (spec §5 *Printed date and time*, *Grams warning*, §7 *UI helpers*).

AC-PRS-02 (grams), AC-PRS-05, AC-PRS-06, AC-PRS-08.
"""

from datetime import UTC, datetime, timedelta

import pytest

from printlog.ui import messages
from printlog.ui.parsing import (
    DATE_FIELD,
    TIME_FIELD,
    PrintedAtParseError,
    grams_helper,
    grams_hint,
    minutes_helper,
    parse_decimal,
    parse_printed_at,
)

MENDOZA = "America/Argentina/Mendoza"
NEW_YORK = "America/New_York"  # a zone with DST


@pytest.mark.parametrize(
    ("date_text", "time_text", "expected"),
    [
        ("05/12/2026", "10:30", (2026, 12, 5, 10, 30)),
        ("5/1/2026", "9:05", (2026, 1, 5, 9, 5)),
        (" 05/12/2026 ", " 00:00 ", (2026, 12, 5, 0, 0)),
        ("29/02/2028", "23:59", (2028, 2, 29, 23, 59)),
    ],
)
def test_parse_printed_at_valid(date_text, time_text, expected):
    value = parse_printed_at(date_text, time_text, MENDOZA)
    assert (value.year, value.month, value.day, value.hour, value.minute) == expected
    assert value.utcoffset() == timedelta(hours=-3)
    assert value.second == 0 and value.fold == 0


@pytest.mark.parametrize(
    "date_text",
    ["31/02/2026", "29/02/2027", "２７/01/2026", "", "  ", "2026-12-05", "05/12/26", "00/01/2026",
     "05/13/2026", "05/12/0000", "05.12.2026", "005/12/2026"],
)
def test_invalid_date(date_text):
    # AC-PRS-08
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_at(date_text, "10:30", MENDOZA)
    assert info.value.errors == {DATE_FIELD: messages.INVALID_DATE}


@pytest.mark.parametrize(
    "time_text", ["25:00", "24:00", "10:5", "10:60", "", "10", "1030", "10:30:00", "１0:30", "-1:30"]
)
def test_invalid_time(time_text):
    # AC-PRS-08
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_at("05/12/2026", time_text, MENDOZA)
    assert info.value.errors == {TIME_FIELD: messages.INVALID_TIME}


def test_both_invalid_report_both():
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_at("31/02/2026", "25:00", MENDOZA)
    assert info.value.errors == {DATE_FIELD: messages.INVALID_DATE, TIME_FIELD: messages.INVALID_TIME}


def test_dst_gap_does_not_raise():
    # 2026-03-08 02:30 does not exist in New York; fold=0 uses the offset before the gap.
    value = parse_printed_at("08/03/2026", "02:30", NEW_YORK)
    assert value.fold == 0
    assert value.utcoffset() == timedelta(hours=-5)


def test_dst_overlap_uses_fold_zero():
    # 2026-11-01 01:30 happens twice in New York; fold=0 is the first (EDT).
    value = parse_printed_at("01/11/2026", "01:30", NEW_YORK)
    assert value.fold == 0
    assert value.astimezone(UTC) == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)


def test_conversion_error_is_the_date_message():
    # 31/12/9999 23:59 at UTC-3 falls after `datetime.max` in UTC.
    with pytest.raises(PrintedAtParseError) as info:
        parse_printed_at("31/12/9999", "23:59", MENDOZA)
    assert info.value.errors == {DATE_FIELD: messages.INVALID_DATE}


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
