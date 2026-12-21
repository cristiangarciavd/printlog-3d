"""Pure helpers of the D31 job list toolbar (`ui/dashboard.py`, #137)."""

from datetime import date

import pytest

from printlog.services.print_job import JobFilter, JobPage
from printlog.ui import dashboard, messages
from printlog.ui.parsing import PrintedAtParseError


def test_has_filters():
    assert not dashboard.has_filters(JobFilter())
    assert not dashboard.has_filters(JobFilter(part_name="   "))
    assert dashboard.has_filters(JobFilter(part_name="a"))
    assert dashboard.has_filters(JobFilter(status="FAILED"))
    assert dashboard.has_filters(JobFilter(date_to=date(2026, 1, 1)))


def test_filters_summary():
    """D31 default 17: toolbar order, joined by ` · `; no filter -> *"Todos los trabajos."*."""
    assert dashboard.filters_summary(JobFilter(), {}, {}) == messages.RECALCULATE_NO_FILTERS == "Todos los trabajos."
    filters = JobFilter("FAILED", " soporte ", 1, "pla", date(2026, 12, 1), date(2026, 12, 31))
    assert dashboard.filters_summary(filters, {1: "P1"}, {"pla": "PLA"}) == (
        "Filtros: FAILED · pieza «soporte» · Impresora P1 · Material PLA"
        " · desde 01/12/2026 · hasta 31/12/2026"
    )
    assert dashboard.filters_summary(JobFilter(printer_id=1), {1: "P1"}, {}) == "Filtros: Impresora P1"


def test_pager_range():
    """es-AR integers, en dash (AC-DSH-94)."""
    page = JobPage(items=[object()] * 50, total=2000, page=20)
    assert dashboard.pager_range(page, 50) == "951–1.000 de 2.000"
    assert dashboard.pager_range(JobPage(items=[object()] * 3, total=23, page=3), 10) == "21–23 de 23"
    assert dashboard.page_count(0, 10) == 1
    assert dashboard.page_count(23, 10) == 3


def test_default_direction():
    assert dashboard.default_descending("printed_at")
    assert dashboard.default_descending("total_cost")
    assert not dashboard.default_descending("part_name")


def test_parse_filter_date():
    assert dashboard.parse_filter_date("1/2/2026") == date(2026, 2, 1)
    for text in ("01/1", "31/02/2026", "2026-01-01"):
        with pytest.raises(PrintedAtParseError):
            dashboard.parse_filter_date(text)
