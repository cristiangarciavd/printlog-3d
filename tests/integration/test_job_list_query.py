"""The filtered, sorted and paged job query and the scoped bulk refresh (D31).

Spec §5 *Paging, filters and sort* (*Service*, *Where clause*, *Sort*),
§3.1 `part_name_key` and §4.2 *Bulk*: AC-DB-21, AC-DSH-75 to AC-DSH-80.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from printlog import config
from printlog.models import Filament, PrintJob, PrintJobFilament, Printer
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.print_job import JobFilter, JobSort

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _printer(db, name="P1") -> Printer:
    data = PrinterCreate(name=name, power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    return printer_service.create_printer(db, data)


def _filament(db, material="PLA", color="Negro") -> Filament:
    data = FilamentCreate(brand="Grilon3", material=material, color=color, price_per_kg=20000)
    return filament_service.create_filament(db, data)


def _job(
    db,
    printer: Printer,
    part_name: str = "P",
    *,
    printed_at: datetime = NOW,
    total_cost: int = 1,
    status: str = "OK",
    materials: tuple[str, ...] = ("PLA",),
    filament: Filament | None = None,
) -> PrintJob:
    """A row inserted directly through the ORM (no pricing), committed."""
    filament = filament or db.query(Filament).first() or _filament(db)
    job = PrintJob(
        part_name=part_name,
        printer_id=printer.id,
        print_time_minutes=1,
        status=status,
        failure_reason="r" if status == "FAILED" else None,
        printed_at=printed_at,
        printer_name_snapshot=printer.name,
        printer_power_watts_snapshot=1,
        printer_spare_parts_cost_snapshot=1,
        printer_useful_life_hours_snapshot=1,
        kwh_cost_snapshot=1,
        error_margin_percent_snapshot=0,
        production_cost=total_cost,
        supplies_cost=0,
        labour_cost=0,
        total_cost=total_cost,
        created_at=NOW,
        updated_at=NOW,
    )
    # The unique `(job, filament)` pair does not matter here: one filament
    # row per line position is enough, since only the snapshots are read.
    extra = db.query(Filament).order_by(Filament.id).all()
    while len(extra) < len(materials):
        extra.append(_filament(db, color=f"C{len(extra)}"))
    job.filament_lines = [
        PrintJobFilament(
            position=i,
            filament_id=extra[i].id,
            grams_used=Decimal("1.0"),
            filament_label_snapshot="x",
            filament_material_snapshot=material,
            filament_color_snapshot="c",
            filament_brand_snapshot="b",
            filament_price_kg_snapshot=1,
        )
        for i, material in enumerate(materials)
    ]
    db.add(job)
    db.commit()
    return job


def _names(page: job_service.JobPage) -> list[str]:
    return [job.part_name for job in page.items]


def _ids(db, filters=None, sort=None) -> list[int]:
    return [job.id for job in job_service.list_jobs(db, filters, sort, page_size=50).items]


# --- AC-DB-21: part_name_key -------------------------------------------------------


def test_part_name_key_follows_part_name(db):  # AC-DB-21
    printer, filament = _printer(db), _filament(db)
    data = {
        "part_name": "Ácido",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 10}],
        "print_time_minutes": 5,
        "status": "OK",
    }
    job = job_service.create_job(db, PrintJobCreate(**data))
    assert job.part_name_key == "acido"
    job = job_service.update_job(db, job.id, PrintJobUpdate(part_name="Base"))
    assert job.part_name_key == "base"
    job = job_service.update_job(db, job.id, PrintJobUpdate(notes="n"))
    assert job.part_name_key == "base"
    direct = _job(db, printer, "Ñu")
    db.expire_all()
    assert db.get(PrintJob, direct.id).part_name_key == "nu"


# --- AC-DSH-75: sort and tie-break -------------------------------------------------


def test_sort_keys_and_tie_break(db):  # AC-DSH-75
    printer = _printer(db)
    day1 = datetime(2026, 12, 1, 12, tzinfo=UTC)
    a = _job(db, printer, "Soporte", printed_at=day1, total_cost=900).id
    b = _job(db, printer, "soporte", printed_at=day1, total_cost=900).id
    c = _job(db, printer, "Árbol", printed_at=datetime(2026, 12, 3, 12, tzinfo=UTC), total_cost=500).id

    def ids(key, descending):
        return _ids(db, sort=JobSort(key=key, descending=descending))

    assert ids("printed_at", True) == [c, b, a]
    assert ids("printed_at", False) == [a, b, c]
    assert ids("total_cost", True) == [b, a, c]
    assert ids("total_cost", False) == [c, b, a]
    assert ids("part_name", False) == [c, b, a]
    assert ids("part_name", True) == [b, a, c]
    assert _ids(db) == [c, b, a]  # default: `printed_at` descending


# --- AC-DSH-76: part-name search ---------------------------------------------------


def test_part_name_search(db):  # AC-DSH-76
    printer = _printer(db)
    for name in ("Soporte Ñandú", "soporte", "Caja", "100%_off", "100xyoff"):
        _job(db, printer, name)

    def names(text):
        page = job_service.list_jobs(db, JobFilter(part_name=text), page_size=50)
        return sorted(_names(page))

    assert names("SOPORTE") == ["Soporte Ñandú", "soporte"]
    assert names("nandu") == ["Soporte Ñandú"]
    assert len(names("  ")) == 5  # empty after trimming: no filter
    assert names("%_") == ["100%_off"]  # `%` and `_` are literal


# --- AC-DSH-77: paging --------------------------------------------------------------


def test_paging_clamps_and_counts(db):  # AC-DSH-77
    printer = _printer(db)
    for i in range(23):
        _job(db, printer, f"J{i}", printed_at=NOW + timedelta(minutes=i))
    first = job_service.list_jobs(db, page=1, page_size=10)
    assert (len(first.items), first.total, first.page) == (10, 23, 1)
    third = job_service.list_jobs(db, page=3, page_size=10)
    assert (len(third.items), third.total, third.page) == (3, 23, 3)
    clamped = job_service.list_jobs(db, page=4, page_size=10)
    assert clamped.page == 3 and [j.id for j in clamped.items] == [j.id for j in third.items]
    zero = job_service.list_jobs(db, page=0, page_size=10)
    assert zero.page == 1 and [j.id for j in zero.items] == [j.id for j in first.items]
    seen = [j.id for p in (1, 2, 3) for j in job_service.list_jobs(db, page=p).items]
    assert sorted(seen) == list(range(1, 24))  # no row repeated or skipped
    assert job_service.count_jobs(db) == 23


def test_paging_with_no_match(db):
    page = job_service.list_jobs(db, JobFilter(part_name="nada"), page=5)
    assert (page.items, page.total, page.page) == ([], 0, 1)


# --- AC-DSH-78: printer, material, dates, status ---------------------------------


@pytest.fixture
def buenos_aires(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "America/Argentina/Buenos_Aires")
    config.get_settings.cache_clear()


def test_printer_material_date_and_status_filters(db, buenos_aires):  # AC-DSH-78
    p1, p2 = _printer(db, "P1"), _printer(db, "P2")
    printer_service.deactivate_printer(db, p1.id)
    day2 = datetime(2026, 12, 2, 3, tzinfo=UTC)  # 02/12 00:00 local
    day3 = datetime(2026, 12, 3, 3, tzinfo=UTC)  # 03/12 00:00 local
    mixed = _job(db, p1, "Mixto", printed_at=day2, materials=("PLA", "PETG"), status="FAILED").id
    lower = _job(db, p2, "Minúscula", printed_at=day3, materials=("pla",)).id
    petg = _job(db, p2, "Solo PETG", printed_at=day3, materials=("PETG",), status="FAILED").id
    other = _job(db, p1, "Otro", printed_at=day3, materials=("TPU",)).id

    assert set(_ids(db, JobFilter(printer_id=p1.id))) == {mixed, other}
    assert set(_ids(db, JobFilter(material_key="pla"))) == {mixed, lower}
    assert _ids(db, JobFilter(date_from=date(2026, 12, 2), date_to=date(2026, 12, 2))) == [mixed]
    assert _ids(db, JobFilter(date_from=date(2026, 12, 5), date_to=date(2026, 12, 1))) == []
    assert _ids(db, JobFilter(status="FAILED", material_key="pla")) == [mixed]
    assert petg not in _ids(db, JobFilter(material_key="pla"))
    assert _ids(db, JobFilter(material_key="abs")) == []  # no spelling folds to it


# --- AC-DSH-79: list_job_materials --------------------------------------------------


def test_list_job_materials(db):  # AC-DSH-79
    printer = _printer(db)
    _job(db, printer, materials=("PLA", "PETG"))
    _job(db, printer, materials=("pla",))
    _job(db, printer, materials=("Pla",))
    assert job_service.list_job_materials(db) == [("petg", "PETG"), ("pla", "PLA")]


# --- AC-DSH-80: scoped bulk recalculation ------------------------------------------


def test_recalculate_jobs_uses_the_filter(db, caplog):  # AC-DSH-80
    p1, p2 = _printer(db, "P1"), _printer(db, "P2")
    filament = _filament(db)

    def create(printer, status, name):
        data = {
            "part_name": name,
            "printer_id": printer.id,
            "filaments": [{"filament_id": filament.id, "grams_used": 10}],
            "print_time_minutes": 30,
            "status": status,
            "failure_reason": "r" if status == "FAILED" else None,
        }
        return job_service.create_job(db, PrintJobCreate(**data)).id

    target = {create(p1, "FAILED", f"Soporte {i}") for i in range(5)}
    for i in range(7):
        create(p1, "FAILED", f"Caja {i}")
    for i in range(18):
        create(p2 if i % 2 else p1, "OK", f"Soporte OK {i}")
    before = {j.id: j.total_cost for j in job_service.list_jobs(db, page_size=50).items}
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=40000))

    caplog.set_level(logging.INFO, logger="printlog")
    filters = JobFilter(status="FAILED", printer_id=p1.id, part_name="soporte")
    assert job_service.recalculate_jobs(db, filters) == 5

    db.expire_all()
    after = {j.id: j.total_cost for j in job_service.list_jobs(db, page_size=50).items}
    assert {i for i in after if after[i] != before[i]} == target
    (line,) = [r.getMessage() for r in caplog.records if "Recalculated" in r.getMessage()]
    assert line == "Recalculated 5 print jobs (status filter: FAILED)"
    assert "oporte" not in line and "P1" not in line


def test_recalculate_jobs_rejects_a_bare_status(db):
    with pytest.raises(TypeError):
        job_service.recalculate_jobs(db, "OK")


@pytest.mark.parametrize("key", ["printed_at", "total_cost", "part_name"])
@pytest.mark.parametrize("descending", [True, False])
def test_job_page_of_matches_list_jobs(db, key, descending):
    """`job_page_of()` is the page `list_jobs()` shows the job on (§5 *Which page*), ties included."""
    printer = _printer(db)
    other = _printer(db, "P2")
    jobs = [
        _job(
            db,
            printer if i % 3 else other,
            part_name=f"Pieza {i % 4}",
            printed_at=NOW - timedelta(days=i % 5),
            total_cost=100 * (i % 6),
        )
        for i in range(23)
    ]
    sort = JobSort(key=key, descending=descending)
    for filters in (JobFilter(), JobFilter(printer_id=printer.id)):
        pages: dict[int, int] = {}
        for page in range(1, 5):
            for job in job_service.list_jobs(db, filters, sort, page, 10).items:
                pages.setdefault(job.id, page)
        for job in jobs:
            assert job_service.job_page_of(db, job.id, filters, sort, 10) == pages.get(job.id)
    assert job_service.job_page_of(db, 99999) is None
