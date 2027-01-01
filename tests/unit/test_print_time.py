"""Pure helpers of the print time input (spec §5 *Print time input*, D33, #160).

AC-PRS-06 (helper in both modes), the split-mode checks of AC-JOB-82 /
AC-CALC-33, the conversions of AC-JOB-84 / AC-CALC-34 and the stored mode of
AC-JOB-87.
"""

import pytest

from printlog.ui import messages
from printlog.ui.parsing import minutes_helper
from printlog.ui.print_time import (
    HOURS,
    INVALID,
    MINS,
    MINUTES,
    SPLIT,
    minutes_mode_text,
    split_errors,
    split_helper,
    split_minutes_text,
    split_total,
    stored_mode,
    to_minutes,
    to_split,
)

MAX_H = messages.PRINT_TIME_HOURS_MAX
MAX_M = messages.PRINT_TIME_MINUTES_MAX
AT_LEAST_1 = messages.AT_LEAST.format(ge=1)


def test_helper_in_both_modes():  # AC-PRS-06
    assert minutes_helper("135") == "= 2 h 15 min"
    assert split_helper("2", "15") == "= 2 h 15 min"
    assert split_helper("7", "") == "= 7 h"
    assert split_helper("", "45") == "= 45 min"
    assert split_helper("336", "") == "= 336 h"


@pytest.mark.parametrize(
    ("hours", "minutes"),
    [("", ""), ("0", "0"), ("336", "1"), ("1,5", ""), ("-1", ""), ("", "abc"), ("", "60")],
)
def test_helper_empty_while_invalid(hours, minutes):
    assert split_helper(hours, minutes) == ""


@pytest.mark.parametrize(
    ("hours", "minutes", "expected"),
    [
        ("2", "15", {}),
        ("7", "", {}),
        ("", "45", {}),
        ("336", "0", {}),
        ("", "60", {MINS: MAX_M}),
        ("337", "", {HOURS: MAX_H}),
        ("336", "1", {HOURS: MAX_H}),  # total over 20160
        ("0", "0", {HOURS: AT_LEAST_1}),
        ("0", "", {HOURS: AT_LEAST_1}),
        ("1,5", "", {HOURS: messages.INVALID_NUMBER}),
        ("-1", "", {HOURS: messages.NOT_NEGATIVE}),
        ("", "abc", {MINS: messages.INVALID_NUMBER}),
        ("", "-1", {MINS: messages.NOT_NEGATIVE}),
        ("", "", {HOURS: messages.REQUIRED}),
        ("  ", " ", {HOURS: messages.REQUIRED}),
        ("336", "60", {MINS: MAX_M}),  # pair checks only when both pass their own
        ("abc", "60", {HOURS: messages.INVALID_NUMBER, MINS: MAX_M}),
    ],
)
def test_split_errors(hours, minutes, expected):
    assert split_errors(hours, minutes) == expected


def test_both_empty_is_an_error_only_when_required():
    assert split_errors("", "", require=False) == {}
    assert split_errors("0", "", require=False) == {HOURS: AT_LEAST_1}


@pytest.mark.parametrize(
    ("hours", "minutes", "total"),
    [("2", "15", 135), ("7", "", 420), ("", "45", 45), ("1", "90", 150), ("", "", None),
     ("abc", "", None), ("-1", "5", None), ("1.000", "", 60000)],
)
def test_split_total(hours, minutes, total):
    assert split_total(hours, minutes) == total


@pytest.mark.parametrize(
    ("hours", "minutes", "text"),
    [("2", "15", "135"), ("7", "", "420"), ("", "", ""), ("0", "0", "0"), ("336", "59", "20219"),
     ("337", "", INVALID), ("", "60", INVALID), ("1,5", "", INVALID), ("-1", "", INVALID)],
)
def test_split_minutes_text_compares_by_total(hours, minutes, text):
    assert split_minutes_text(hours, minutes) == text


@pytest.mark.parametrize(
    ("typed", "text"),
    [("135", "135"), ("060", "60"), ("1.230", "1230"), ("", ""), ("0", "0"), ("abc", "abc"),
     ("-1", "-1"), ("1,5", "1,5")],
)
def test_minutes_mode_text(typed, text):
    assert minutes_mode_text(typed) == text


@pytest.mark.parametrize(
    ("minutes", "split"),
    [("135", ("2", "15")), ("420", ("7", "0")), ("", ("", "")), ("30000", ("500", "0")),
     ("1.230", ("20", "30")), ("0", ("0", "0")), ("abc", None), ("1,5", None), ("-1", None)],
)
def test_to_split(minutes, split):
    assert to_split(minutes) == split


@pytest.mark.parametrize(
    ("hours", "minutes", "text"),
    [("2", "30", "150"), ("1", "90", "150"), ("2", "", "120"), ("", "", ""), ("", "45", "45"),
     ("500", "0", "30000"), ("abc", "", None), ("1,5", "", None), ("", "-1", None)],
)
def test_to_minutes(hours, minutes, text):
    assert to_minutes(hours, minutes) == text


@pytest.mark.parametrize(
    ("value", "mode"),
    [("minutes", MINUTES), ("split", SPLIT), ("hours", SPLIT), (None, SPLIT), (1, SPLIT),
     (["minutes"], SPLIT)],
)
def test_stored_mode(value, mode):
    assert stored_mode(value) == mode
