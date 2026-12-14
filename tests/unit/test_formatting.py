"""`ui/formatting.py`: es-AR display formats and the selector label builder (#25)."""

import ast
import inspect
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from printlog.services import pricing
from printlog.ui import formatting


def test_format_ars_is_the_pricing_one():
    assert formatting.format_ars is pricing.format_ars


def test_module_imports_no_nicegui_and_no_locale():
    tree = ast.parse(inspect.getsource(formatting))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    assert not any(n.split(".")[0] in {"nicegui", "locale", "babel"} for n in names)


@pytest.mark.parametrize(
    ("n", "expected"),
    [(0, "0"), (999, "999"), (1500, "1.500"), (1000000, "1.000.000"), (-5, "-5"), (-1500, "-1.500")],
)
def test_format_int(n, expected):
    assert formatting.format_int(n) == expected


@pytest.mark.parametrize("bad", [True, 1.5, Decimal("1"), "1"])
def test_format_int_rejects_non_int(bad):
    with pytest.raises(TypeError):
        formatting.format_int(bad)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("27.2"), "27,2 g"),
        (Decimal("1500.0"), "1.500,0 g"),
        (Decimal("0.1"), "0,1 g"),
        (5000, "5.000,0 g"),
        (Decimal("1234567.8"), "1.234.567,8 g"),
        (Decimal("27.32"), "27,4 g"),
        (Decimal("27.30"), "27,3 g"),
        (Decimal("27.301"), "27,4 g"),
        (Decimal("-5"), "-5,0 g"),
        (Decimal("-5.25"), "-5,2 g"),
        (Decimal("0"), "0,0 g"),
        (Decimal("1E+30"), "1.000.000.000.000.000.000.000.000.000.000,0 g"),
    ],
)
def test_format_grams(value, expected):
    assert formatting.format_grams(value) == expected


@pytest.mark.parametrize("bad", [27.2, True, "27,2", None])
def test_format_grams_rejects_wrong_types(bad):
    with pytest.raises(TypeError):
        formatting.format_grams(bad)


@pytest.mark.parametrize("bad", [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_format_grams_rejects_non_finite(bad):
    with pytest.raises(ValueError):
        formatting.format_grams(bad)


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (0, "0 min"),
        (45, "45 min"),
        (59, "59 min"),
        (60, "1 h"),
        (61, "1 h 1 min"),
        (120, "2 h"),
        (135, "2 h 15 min"),
        (20160, "336 h"),
    ],
)
def test_format_duration(minutes, expected):
    assert formatting.format_duration(minutes) == expected


def test_format_duration_rejects_negative_and_bool():
    with pytest.raises(ValueError):
        formatting.format_duration(-1)
    with pytest.raises(TypeError):
        formatting.format_duration(True)
    with pytest.raises(TypeError):
        formatting.format_duration(1.0)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2026, 3, 1, 2, 30, tzinfo=UTC), "28/02/2026"),  # AC-DSH-08, D22: no time
        (datetime(2026, 1, 5, 12, 7, 59, tzinfo=UTC), "05/01/2026"),
        (datetime(2026, 12, 14, 3, 0, tzinfo=UTC), "14/12/2026"),  # a D22 job: local 00:00
    ],
)
def test_format_date(settings, value, expected):
    assert settings.timezone == "America/Argentina/Mendoza"
    assert formatting.format_date(value) == expected


def test_format_date_uses_the_configured_timezone(settings, monkeypatch):
    from printlog import config

    monkeypatch.setenv("TIMEZONE", "UTC")
    config.get_settings.cache_clear()
    assert formatting.format_date(datetime(2026, 3, 1, 2, 30, tzinfo=UTC)) == "01/03/2026"


def test_format_date_rejects_naive(settings):
    with pytest.raises(ValueError):
        formatting.format_date(datetime(2026, 1, 5, 12, 7))


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("a" * 20, "a" * 20),
        ("a" * 60, "a" * 60),
        ("a" * 61, "a" * 60 + "\u2026"),
        ("a" * 75, "a" * 60 + "\u2026"),
        ("Se despegó\nde la cama", "Se despegó de la cama"),
        ("  Se\tdespegó \r\n\r\n de   la cama \n", "Se despegó de la cama"),
        ("", ""),
    ],
)
def test_failure_reason_preview(reason, expected):
    assert formatting.failure_reason_preview(reason) == expected


def test_failure_reason_preview_counts_the_collapsed_text():
    reason = "a" * 29 + "   " + "b" * 29  # 61 characters before, 59 after collapsing
    assert len(reason) == 61
    result = formatting.failure_reason_preview(reason)
    assert result == "a" * 29 + " " + "b" * 29
    assert len(result) == 59


def test_failure_reason_preview_ellipsis_is_one_character():
    result = formatting.failure_reason_preview("x" * 100)
    assert len(result) == 61
    assert result.endswith("…")


def test_selector_labels_ac_cat_08():
    labels = formatting.selector_labels([(1, "Bambu", True), (2, "bambú", True), (3, "Prusa", True)])
    assert labels == {1: "Bambu (#1)", 2: "bambú (#2)", 3: "Prusa"}
    assert list(labels) == [1, 2, 3]


def test_selector_labels_ac_cat_09():
    labels = formatting.selector_labels(
        [(4, "PLA Negro (Grilon3)", True), (7, "PLA Negro (Grilon3)", True)]
    )
    assert labels == {4: "PLA Negro (Grilon3) (#4)", 7: "PLA Negro (Grilon3) (#7)"}


def test_selector_labels_ac_cat_18():
    labels = formatting.selector_labels([(1, "Bambu", False), (2, "Bambu", True)])
    assert labels == {1: "Bambu (#1) (inactivo)", 2: "Bambu (#2)"}


def test_selector_labels_inactive_without_duplicates():
    assert formatting.selector_labels([(5, "Ender", False)]) == {5: "Ender (inactivo)"}


def test_selector_labels_single_and_empty():
    assert formatting.selector_labels([(1, "Prusa", True)]) == {1: "Prusa"}
    assert formatting.selector_labels([]) == {}


def test_selector_labels_keep_original_text():
    labels = formatting.selector_labels([(1, "ÉNDER", True), (2, "Prusa MK4", True)])
    assert labels == {1: "ÉNDER", 2: "Prusa MK4"}


def test_selector_labels_use_the_catalog_sort_key(monkeypatch):
    calls = []

    def fake_key(s):
        calls.append(s)
        return "same"

    monkeypatch.setattr(formatting, "sort_key", fake_key)
    labels = formatting.selector_labels([(1, "A", True), (2, "B", True)])
    assert labels == {1: "A (#1)", 2: "B (#2)"}
    assert calls


def test_selector_labels_with_filament_label():
    from types import SimpleNamespace

    a = SimpleNamespace(material="PLA", color="Negro", brand="Grilon3")
    b = SimpleNamespace(material="pla", color="negro", brand="grilon3")
    labels = formatting.selector_labels(
        [(4, pricing.filament_label(a), True), (7, pricing.filament_label(b), False)]
    )
    assert labels == {4: "PLA Negro (Grilon3) (#4)", 7: "pla negro (grilon3) (#7) (inactivo)"}
