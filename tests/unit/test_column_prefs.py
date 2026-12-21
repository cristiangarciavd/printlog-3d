"""Pure helpers of `ui/column_prefs.py` (decision D24, #72)."""

from datetime import date

import pytest

from printlog.services.print_job import JobFilter, JobSort
from printlog.ui import column_prefs as cp

HIDEABLE = ["date", "printer", "filament", "grams", "duration", "status", "supplies", "cost", "x2", "x3", "x4", "x5"]


def test_columns():
    assert [c.key for c in cp.COLUMNS] == ["image", "date", "part", "printer", "filament"] + [
        "grams",
        "duration",
        "status",
        "supplies",
        "cost",
        "x2",
        "x3",
        "x4",
        "x5",
        "actions",
    ]
    assert [c.key for c in cp.HIDEABLE] == HIDEABLE
    assert [c.header for c in cp.HIDEABLE] == [
        "Fecha", "Impresora", "Filamento", "Gramos", "Duración", "Estado", "Insumos", "Costo", "2x", "3x", "4x", "5x"
    ]
    numeric = {c.key for c in cp.COLUMNS if c.numeric}
    assert numeric == {"grams", "duration", "supplies", "cost", "x2", "x3", "x4", "x5"}


def _track(key: str, track: str) -> str:
    return f"var(--jl-track-{key}, {track})"


def test_full_grid_template():
    """#68 tracks, with `Pieza` at 3fr so it is the widest text column; each
    resizable track behind its drag variable (#76)."""
    assert cp.grid_template(cp.visible_columns([])) == " ".join(
        [
            "48px",
            _track("date", "auto"),
            _track("part", "minmax(min-content, 3fr)"),
            _track("printer", "minmax(min-content, 1.5fr)"),
            _track("filament", "minmax(min-content, 2fr)"),
            _track("grams", "auto"),
            _track("duration", "auto"),
            _track("status", "minmax(min-content, 1.5fr)"),
            _track("supplies", "auto"),
            _track("cost", "auto"),
            _track("x2", "auto"),
            _track("x3", "auto"),
            _track("x4", "auto"),
            _track("x5", "auto"),
            "auto",
        ]
    )


def test_resizable_columns():
    """#76: every header but the thumbnail and `Acciones` has a handle; minimums."""
    assert list(cp.RESIZABLE) == HIDEABLE[:1] + ["part"] + HIDEABLE[1:]
    assert {k: c.min_width for k, c in cp.RESIZABLE.items() if c.min_width != 40} == {
        "part": 80,
        "printer": 80,
        "filament": 80,
    }
    assert cp.MAX_WIDTH == 600
    assert cp.RESIZABLE["part"].track_var == "--jl-track-part"
    assert cp.RESIZABLE["part"].width_var == "--jl-w-part"


def test_grid_template_with_widths():
    """#76: stored widths replace the default track; clamped; others keep the default."""
    columns = cp.visible_columns(["date", "grams", "duration", "status", "supplies", "cost", "x2", "x3", "x4", "x5"])
    widths = {"part": 250.4, "printer": 10, "filament": 9999, "actions": 300, "date": 120}
    assert cp.grid_template(columns, widths) == " ".join(
        [
            "48px",
            _track("part", "minmax(min-content, 250px)"),
            _track("printer", "minmax(min-content, 80px)"),
            _track("filament", "minmax(min-content, 600px)"),
            "auto",
        ]
    )
    assert cp.width_style(columns, widths) == (
        "--jl-w-part: 250px; --jl-w-printer: 80px; --jl-w-filament: 600px"
    )
    assert cp.grid_template(columns, {}) == cp.grid_template(columns)
    assert cp.width_style(columns, {}) == ""
    # a column with no stored width keeps its default, a bad stored value too
    assert cp.grid_template(columns, {"part": -5, "printer": True}) == cp.grid_template(columns)
    numeric = cp.visible_columns([])
    assert _track("grams", "minmax(min-content, 40px)") in cp.grid_template(numeric, {"grams": 3})


@pytest.mark.parametrize(
    ("entry", "widths"),
    [
        (None, {}),
        ("broken", {}),
        ({"widths": "part"}, {}),
        ({"widths": ["part", 200]}, {}),
        ({"widths": {"part": 200, "x2": 70.6}}, {"part": 200, "x2": 71}),
        ({"widths": {"part": 5, "filament": 601, "date": 1e9}}, {"part": 80, "filament": 600, "date": 600}),
        (
            {"widths": {"image": 100, "actions": 100, "bogus": 100, "x3": "90", "x4": None, "x5": "70"}},
            {},
        ),
        ({"widths": {"part": -1, "printer": 0, "x2": True, "x3": float("nan")}}, {}),
        ({"widths": {"x3": float("inf")}}, {}),
        ({"widths": {"x5": 10, "x4": 90}}, {"x5": 40, "x4": 90}),  # AC-DSH-72
        ({"widths": {"x5": 9999}}, {"x5": 600}),
    ],
)
def test_stored_widths(entry, widths):
    assert cp.stored_widths(entry) == widths


@pytest.mark.parametrize(
    ("payload", "parsed"),
    [
        ({"column": "part", "width": 321}, ("part", 321)),
        ({"column": "part", "width": 321.6}, ("part", 322)),
        ({"column": "part", "width": 20}, ("part", 80)),
        ({"column": "x2", "width": 20}, ("x2", 40)),
        ({"column": "filament", "width": 5000}, ("filament", 600)),
        ({"column": "bogus", "width": 200}, None),
        ({"column": "image", "width": 200}, None),
        ({"column": "actions", "width": 200}, None),
        ({"column": None, "width": 200}, None),
        ({"column": "part", "width": "200"}, None),
        ({"column": "part", "width": None}, None),
        ({"column": "part", "width": True}, None),
        ({"column": "part", "width": -200}, None),
        ({"column": "part", "width": 0}, None),
        ({"column": "part", "width": float("nan")}, None),
        ({"column": "part"}, None),
        ({"width": 200}, None),
        ("part", None),
        (["part", 200], None),
        (None, None),
        (200, None),
    ],
)
def test_parse_resize(payload, parsed):
    assert cp.parse_resize(payload) == parsed


def test_entry_with_width():
    assert cp.entry_with_width(None, "part", 250) == {"hidden": [], "widths": {"part": 250}}
    entry = {"hidden": ["x2"], "widths": {"part": 250, "bogus": 3}, "other": 1}
    assert cp.entry_with_width(entry, "filament", 120) == {
        "hidden": ["x2"],
        "widths": {"part": 250, "filament": 120},
    }
    assert cp.entry_with_width(entry, "part", 90)["widths"] == {"part": 90}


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
        "supplies",
        "cost",
        "x3",
        "x4",
        "x5",
        "actions",
    ]
    assert [c.key for c in cp.visible_columns(HIDEABLE)] == ["image", "part", "actions"]


def test_entry_from_before_5x():
    """AC-DSH-71: an entry stored before `5x` existed keeps its choices and shows `5x`."""
    entry = {"hidden": ["x2"], "widths": {"x4": 90}}
    hidden = cp.hidden_columns(entry)
    assert hidden == {"x2"}
    assert [c.key for c in cp.visible_columns(hidden)][-3:] == ["x4", "x5", "actions"]
    assert cp.stored_widths(entry) == {"x4": 90}
    assert cp.RESIZABLE["x5"].width_var == "--jl-w-x5"


def test_updated_entry():
    assert cp.updated_entry(None, ["x4", "x2", "bogus"]) == {"hidden": ["x2", "x4"]}
    assert cp.updated_entry("broken", []) == {"hidden": []}
    kept = cp.updated_entry({"hidden": ["x3"], "widths": {"part": 300}, "other": 1}, ["x2"])
    assert kept == {"hidden": ["x2"], "widths": {"part": 300}}
    assert cp.updated_entry({"widths": "bad"}, []) == {"hidden": []}
    cleaned = cp.updated_entry({"widths": {"part": 10, "bogus": 3}}, [])
    assert cleaned == {"hidden": [], "widths": {"part": 80}}


# --- D31 keys (#137) ---


def test_pre_d31_entry_loads_defaults():
    """AC-DSH-87 (first entry): no D31 keys -> no filter, `Fecha` desc, `10`."""
    entry = {"hidden": ["x2"], "widths": {"x4": 90}}
    assert cp.stored_filters(entry, {1}, {"pla"}) == JobFilter()
    assert cp.stored_sort(entry) == JobSort()
    assert cp.stored_page_size(entry) == 10
    for broken in (None, "x", [], {"filters": "x", "sort": 3, "page_size": "25"}):
        assert cp.stored_filters(broken, {1}, set()) == JobFilter()
        assert cp.stored_sort(broken) == JobSort()
        assert cp.stored_page_size(broken) == 10


def test_invalid_values_dropped_one_by_one():
    """AC-DSH-87 (second entry): `OK` kept; printer, date, sort and size back to defaults."""
    entry = {
        "page_size": 7,
        "sort": {"key": "notes"},
        "filters": {"status": "OK", "printer_id": 999, "date_from": "31/12"},
    }
    assert cp.stored_filters(entry, {1, 2}, set()) == JobFilter(status="OK")
    assert cp.stored_sort(entry) == JobSort()
    assert cp.stored_page_size(entry) == 10


def test_valid_values_kept():
    entry = {
        "page_size": 25,
        "sort": {"key": "total_cost", "descending": False},
        "filters": {
            "status": "FAILED",
            "part_name": "soporte",
            "printer_id": 2,
            "material_key": "pla",
            "date_from": "2026-12-01",
            "date_to": "2026-12-31",
        },
    }
    assert cp.stored_filters(entry, {2}, {"pla"}) == JobFilter(
        "FAILED", "soporte", 2, "pla", date(2026, 12, 1), date(2026, 12, 31)
    )
    assert cp.stored_sort(entry) == JobSort("total_cost", False)
    assert cp.stored_page_size(entry) == 25


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "BROKEN"),
        ("part_name", "x" * 151),
        ("part_name", 3),
        ("printer_id", True),
        ("printer_id", "2"),
        ("material_key", "petg"),
        ("date_to", "2026-02-31"),
        ("date_to", 20261231),
    ],
)
def test_each_invalid_filter_falls_back_alone(field, value):
    entry = {"filters": {"status": "OK", field: value}}
    expected = JobFilter() if field == "status" else JobFilter(status="OK")
    assert cp.stored_filters(entry, {2}, {"pla"}) == expected


def test_sort_and_size_edge_values():
    assert cp.stored_sort({"sort": {"key": "part_name", "descending": "no"}}) == JobSort("part_name", True)
    assert cp.stored_page_size({"page_size": True}) == 10
    assert cp.stored_page_size({"page_size": 50}) == 50


def test_json_round_trip():
    filters = JobFilter("OK", "a", 1, "pla", date(2026, 1, 2), None)
    data = cp.filters_json(filters)
    assert data["date_from"] == "2026-01-02" and data["date_to"] is None
    assert cp.stored_filters({"filters": data}, {1}, {"pla"}) == filters
    assert cp.stored_sort({"sort": cp.sort_json(JobSort("part_name", False))}) == JobSort("part_name", False)


def test_column_writes_keep_d31_keys():
    """Hiding and resizing keep `filters`, `sort`, `page_size` (AC-DSH-86)."""
    entry = {"hidden": ["x3"], "filters": {"status": "OK"}, "sort": {"key": "total_cost"}, "page_size": 25}
    hidden = cp.updated_entry(entry, ["x2"])
    assert hidden == {"hidden": ["x2"], "filters": {"status": "OK"}, "sort": {"key": "total_cost"}, "page_size": 25}
    width = cp.entry_with_width(entry, "part", 300)
    assert width["page_size"] == 25 and width["widths"] == {"part": 300}


def test_list_key_write_keeps_columns():
    entry = {"hidden": ["x3"], "widths": {"part": 300}, "page_size": 25, "other": 1}
    new = cp.entry_with_list_key(entry, "sort", {"key": "part_name", "descending": False})
    assert new == {
        "hidden": ["x3"],
        "widths": {"part": 300},
        "page_size": 25,
        "sort": {"key": "part_name", "descending": False},
    }
    assert cp.entry_with_list_key(None, "page_size", 50) == {"page_size": 50}
