"""Pure helpers of `ui/column_prefs.py` (decision D24, #72)."""

import pytest

from printlog.ui import column_prefs as cp

HIDEABLE = ["date", "printer", "filament", "grams", "duration", "status", "cost", "x2", "x3", "x4"]


def test_columns():
    assert [c.key for c in cp.COLUMNS] == ["image", "date", "part", "printer", "filament"] + [
        "grams",
        "duration",
        "status",
        "cost",
        "x2",
        "x3",
        "x4",
        "actions",
    ]
    assert [c.key for c in cp.HIDEABLE] == HIDEABLE
    assert [c.header for c in cp.HIDEABLE] == [
        "Fecha", "Impresora", "Filamento", "Gramos", "Duración", "Estado", "Costo", "2x", "3x", "4x"
    ]
    numeric = {c.key for c in cp.COLUMNS if c.numeric}
    assert numeric == {"grams", "duration", "cost", "x2", "x3", "x4"}


def test_full_grid_template():
    """#68 tracks, with `Pieza` at 3fr so it is the widest text column."""
    assert cp.grid_template(cp.visible_columns([])) == (
        "48px auto minmax(min-content, 3fr) minmax(min-content, 1.5fr) "
        "minmax(min-content, 2fr) auto auto minmax(min-content, 1.5fr) auto auto auto auto auto"
    )


@pytest.mark.parametrize(
    ("entry", "hidden"),
    [
        (None, set()),
        ({}, set()),
        ("x2", set()),
        (["x2"], set()),
        ({"hidden": "x2"}, set()),
        ({"hidden": {"x2": True}}, set()),
        ({"hidden": ["x2", "x4"]}, {"x2", "x4"}),
        ({"hidden": ["x2", "nope", 7, None, "part", "actions", "image"]}, {"x2"}),
        ({"hidden": ["x2", "x2"], "widths": {"part": 200}}, {"x2"}),
    ],
)
def test_hidden_columns(entry, hidden):
    assert cp.hidden_columns(entry) == hidden


def test_visible_columns_keep_order_and_fixed_columns():
    keys = [c.key for c in cp.visible_columns(["x2", "date", "part", "unknown"])]
    assert keys == ["image", "part", "printer", "filament", "grams", "duration", "status"] + [
        "cost",
        "x3",
        "x4",
        "actions",
    ]
    assert [c.key for c in cp.visible_columns(HIDEABLE)] == ["image", "part", "actions"]


def test_updated_entry():
    assert cp.updated_entry(None, ["x4", "x2", "bogus"]) == {"hidden": ["x2", "x4"]}
    assert cp.updated_entry("broken", []) == {"hidden": []}
    kept = cp.updated_entry({"hidden": ["x3"], "widths": {"part": 300}, "other": 1}, ["x2"])
    assert kept == {"hidden": ["x2"], "widths": {"part": 300}}
    assert cp.updated_entry({"widths": "bad"}, []) == {"hidden": []}
