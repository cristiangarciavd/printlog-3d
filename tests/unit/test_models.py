"""AC-DB-03, AC-DB-04, AC-DB-05, AC-DB-13 to AC-DB-15 and the §1.3 Integer range check."""

import math
import warnings
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
from sqlalchemy import Integer, Numeric, delete, func, inspect, select
from sqlalchemy.exc import IntegrityError, SAWarning
from sqlalchemy.orm import Session

from printlog.models import (
    Base,
    Filament,
    PrintJob,
    PrintJobFilament,
    PrintJobSupply,
    Printer,
    Supply,
    User,
)
from printlog.models.types import UTCDateTime
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.printer import POWER_WATTS_MAX, WEAR_COST_PER_HOUR_MAX

MODELS = [User, Printer, Filament, PrintJob, PrintJobFilament, Supply, PrintJobSupply]
NULLABLE = {
    "price_2x", "price_3x", "price_4x", "failure_reason", "image_path", "notes", "supply_id",
}
INTEGER_MONEY = {
    "price_per_kg", "wear_cost_per_hour", "production_cost",
    "price_2x", "price_3x", "price_4x",
    "filament_price_kg_snapshot", "printer_power_watts_snapshot",
    "printer_wear_per_hour_snapshot", "kwh_cost_snapshot", "unit_cost",
    "supplies_cost", "total_cost", "quantity", "unit_cost_snapshot",
}
NOW = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)


def _columns():
    return [(model, column) for model in MODELS for column in model.__table__.columns]


def test_one_base_five_tables():
    assert set(Base.metadata.tables) == {
        "users",
        "printers",
        "filaments",
        "print_jobs",
        "print_job_filaments",
        "supplies",
        "print_job_supplies",
        "cost_variables",
    }


def test_column_types():
    # AC-DB-05
    numeric = [c.name for _, c in _columns() if isinstance(c.type, Numeric)]
    assert numeric == ["grams_used"]
    grams = PrintJobFilament.__table__.c.grams_used.type
    assert (grams.precision, grams.scale) == (10, 1)
    for _, column in _columns():
        if column.name in INTEGER_MONEY:
            assert type(column.type) is Integer, column.name
    for _, column in _columns():
        if column.name in {"created_at", "printed_at", "updated_at"}:
            assert isinstance(column.type, UTCDateTime), column.name
            assert column.server_default is None, column.name
        else:
            assert not isinstance(column.type, UTCDateTime), column.name


def test_nullability():
    # AC-DB-05
    for model, column in _columns():
        assert column.nullable is (column.name in NULLABLE), f"{model.__name__}.{column.name}"


def test_lengths():
    lengths = {
        (t, c.name): c.type.length
        for t, table in Base.metadata.tables.items()
        for c in table.columns
        if getattr(c.type, "length", None)
    }
    assert lengths == {
        ("users", "username"): 50,
        ("users", "hashed_password"): 255,
        ("printers", "name"): 100,
        ("filaments", "brand"): 100,
        ("filaments", "material"): 50,
        ("filaments", "color"): 50,
        ("supplies", "name"): 100,
        ("print_jobs", "part_name"): 150,
        ("print_jobs", "status"): 20,
        ("print_jobs", "image_path"): 255,
        ("print_jobs", "printer_name_snapshot"): 100,
        ("print_job_filaments", "filament_label_snapshot"): 210,
        ("print_job_filaments", "filament_material_snapshot"): 50,
        ("print_job_filaments", "filament_color_snapshot"): 50,
        ("print_job_filaments", "filament_brand_snapshot"): 100,
        ("print_job_supplies", "name_snapshot"): 100,
    }


def test_users_constraints_and_defaults(engine):
    assert User.__table__.c.username.unique is True
    assert User.__table__.c.token_version.default.arg == 0
    assert Printer.__table__.c.is_active.default.arg is True
    assert Filament.__table__.c.is_active.default.arg is True
    assert Supply.__table__.c.is_active.default.arg is True
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(username="admin", hashed_password="x", created_at=NOW))
        db.add(Printer(name="P", power_watts=150, wear_cost_per_hour=100, created_at=NOW))
        db.commit()
        assert db.scalar(select(User.token_version)) == 0
        assert db.scalar(select(Printer.is_active)) is True


def test_print_jobs_table():
    table = PrintJob.__table__
    assert table.dialect_kwargs["sqlite_autoincrement"] is True
    targets = {fk.target_fullname for fk in table.foreign_keys}
    assert targets == {"printers.id"}
    snapshots = {c.name for c in table.columns if c.name.endswith("_snapshot")}
    assert len(snapshots) == 4
    assert {"printed_at", "updated_at"} <= set(table.columns.keys())
    # AC-DB-05: the first schema's filament columns moved to the lines (D26).
    for name in ("filament_id", "grams_used", "filament_label_snapshot", "filament_price_kg_snapshot"):
        assert name not in table.columns


def test_print_job_filaments_table():
    table = PrintJobFilament.__table__
    fks = {fk.parent.name: (fk.target_fullname, fk.ondelete) for fk in table.foreign_keys}
    assert fks == {
        "print_job_id": ("print_jobs.id", "CASCADE"),
        "filament_id": ("filaments.id", None),
    }
    uniques = {
        c.name: tuple(col.name for col in c.columns)
        for c in table.constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    assert uniques == {
        "uq_print_job_filaments_job_position": ("print_job_id", "position"),
        "uq_print_job_filaments_job_filament": ("print_job_id", "filament_id"),
    }
    relationship = inspect(PrintJob).relationships["filament_lines"]
    assert relationship.lazy == "selectin"
    assert relationship.cascade.delete_orphan


def test_print_job_supplies_table():  # D27
    table = PrintJobSupply.__table__
    fks = {fk.parent.name: (fk.target_fullname, fk.ondelete) for fk in table.foreign_keys}
    assert fks == {
        "print_job_id": ("print_jobs.id", "CASCADE"),
        "supply_id": ("supplies.id", None),
    }
    uniques = {
        c.name: tuple(col.name for col in c.columns)
        for c in table.constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    # No unique on `supply_id`: Otro lines (NULL) may repeat; the service checks catalog ones.
    assert uniques == {"uq_print_job_supplies_job_position": ("print_job_id", "position")}
    assert table.c.supply_id.nullable is True
    relationship = inspect(PrintJob).relationships["supply_lines"]
    assert relationship.lazy == "selectin"
    assert relationship.cascade.delete_orphan


def _line(filament, position=0, **overrides):
    values = dict(
        position=position,
        filament_id=filament.id,
        grams_used=Decimal("27.2"),
        filament_label_snapshot=f"{filament.material} {filament.color} ({filament.brand})",
        filament_material_snapshot=filament.material,
        filament_color_snapshot=filament.color,
        filament_brand_snapshot=filament.brand,
        filament_price_kg_snapshot=filament.price_per_kg,
    )
    values.update(overrides)
    return PrintJobFilament(**values)


def _job(printer, filament, **overrides):
    values = dict(
        part_name="Soporte", printer_id=printer.id, print_time_minutes=90, status="OK",
        printed_at=NOW, printer_name_snapshot=printer.name,
        printer_power_watts_snapshot=printer.power_watts,
        printer_wear_per_hour_snapshot=printer.wear_cost_per_hour,
        kwh_cost_snapshot=150, production_cost=659, price_2x=1318, price_3x=1977,
        price_4x=2636, supplies_cost=0, total_cost=659, created_at=NOW, updated_at=NOW,
    )
    values.update(overrides)
    job = PrintJob(**values)
    job.filament_lines = [_line(filament)]
    return job


def test_round_trip_grams_and_longest_label(engine):
    # AC-DB-03 and AC-DB-04
    Base.metadata.create_all(engine)
    filament = Filament(
        brand="b" * 100, material="m" * 50, color="c" * 50,
        price_per_kg=20000, created_at=NOW,
    )
    printer = Printer(name="Bambu Lab A1", power_watts=150, wear_cost_per_hour=100,
                      created_at=NOW)
    with Session(engine) as db:
        db.add_all([filament, printer])
        db.flush()
        job = _job(printer, filament)
        label = job.filament_lines[0].filament_label_snapshot
        assert len(label) == 204
        db.add(job)
        db.commit()
        job_id = job.id
    with Session(engine) as db:
        stored = db.get(PrintJob, job_id)
        (line,) = stored.filament_lines
        assert line.grams_used == Decimal("27.2")
        assert isinstance(line.grams_used, Decimal)
        assert str(line.grams_used) == "27.2"
        assert line.filament_label_snapshot == label
        assert stored.printed_at == NOW


@pytest.fixture
def two_line_job(engine):
    """A committed job with two filament lines; returns `(job_id, printer_id, filament ids)`."""
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        printer = Printer(name="P", power_watts=150, wear_cost_per_hour=100, created_at=NOW)
        one = Filament(brand="B", material="PLA", color="Negro", price_per_kg=1, created_at=NOW)
        two = Filament(brand="B", material="PETG", color="Rojo", price_per_kg=2, created_at=NOW)
        supply = Supply(name="Imán 10 mm", unit_cost=150, created_at=NOW)
        db.add_all([printer, one, two, supply])
        db.flush()
        job = _job(printer, one)
        job.filament_lines.append(_line(two, position=1, grams_used=Decimal("10.5")))
        job.supply_lines = [
            PrintJobSupply(
                position=0, supply_id=supply.id, name_snapshot="Imán 10 mm", quantity=2,
                unit_cost_snapshot=150,
            ),
            PrintJobSupply(
                position=1, supply_id=None, name_snapshot="Caja", quantity=1,
                unit_cost_snapshot=500,
            ),
        ]
        db.add(job)
        db.commit()
        return job.id, printer.id, (one.id, two.id)


def test_deleting_a_job_cascades_to_its_lines(engine, two_line_job):  # AC-DB-13
    job_id, printer_id, filament_ids = two_line_job
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(PrintJobFilament)) == 2
        assert db.scalar(select(func.count()).select_from(PrintJobSupply)) == 2
        # A plain SQL delete: the database's `ON DELETE CASCADE` removes the lines.
        db.execute(delete(PrintJob).where(PrintJob.id == job_id))
        db.commit()
        assert db.scalar(select(func.count()).select_from(PrintJobFilament)) == 0
        assert db.scalar(select(func.count()).select_from(PrintJobSupply)) == 0
        assert db.scalar(select(func.count()).select_from(Supply)) == 1
        assert db.get(Printer, printer_id) is not None
        assert all(db.get(Filament, fid) is not None for fid in filament_ids)


def test_orm_delete_removes_the_lines(engine, two_line_job):  # AC-DB-13
    job_id, _, _ = two_line_job
    with Session(engine) as db:
        db.delete(db.get(PrintJob, job_id))
        db.commit()
        assert db.scalar(select(func.count()).select_from(PrintJobFilament)) == 0
        assert db.scalar(select(func.count()).select_from(PrintJobSupply)) == 0
        assert db.scalar(select(func.count()).select_from(Filament)) == 2
        assert db.scalar(select(func.count()).select_from(Supply)) == 1


def test_supply_line_position_is_unique(engine, two_line_job):  # AC-DB-14 (supply part)
    job_id, _, _ = two_line_job
    with Session(engine) as db:
        db.add(
            PrintJobSupply(
                print_job_id=job_id, position=1, supply_id=None, name_snapshot="Caja",
                quantity=1, unit_cost_snapshot=500,
            )
        )
        with pytest.raises(IntegrityError) as exc:
            db.flush()
        assert "print_job_supplies.print_job_id, print_job_supplies.position" in str(exc.value)


@pytest.mark.parametrize("clash", ["filament_id", "position"])
def test_named_unique_constraints(engine, two_line_job, clash):  # AC-DB-14
    job_id, _, (one, two) = two_line_job
    with Session(engine) as db:
        third = Filament(brand="B", material="ABS", color="Gris", price_per_kg=3, created_at=NOW)
        db.add(third)
        db.flush()
        filament = db.get(Filament, one if clash == "filament_id" else third.id)
        position = 2 if clash == "filament_id" else 1
        line = _line(filament, position=position, print_job_id=job_id)
        db.add(line)
        with pytest.raises(IntegrityError) as exc:
            db.flush()
        name = f"print_job_filaments.print_job_id, print_job_filaments.{clash}"
        assert name in str(exc.value)


def test_lines_loaded_eagerly_in_position_order(engine, two_line_job):  # AC-DB-15
    from printlog.services import print_job as job_service

    job_id, _, (one, two) = two_line_job
    with Session(engine) as db:
        # Swap the stored order, so `position` (not insertion) decides.
        db.execute(
            PrintJobFilament.__table__.update()
            .where(PrintJobFilament.filament_id == one)
            .values(position=5)
        )
        db.commit()
        db.execute(
            PrintJobSupply.__table__.update()
            .where(PrintJobSupply.supply_id.is_not(None))
            .values(position=7)
        )
        db.commit()
    with Session(engine) as db:
        job = job_service.get_job(db, job_id)
    with Session(engine) as db:
        (listed,) = job_service.list_jobs(db)
    for loaded in (job, listed):  # sessions closed: a lazy load would raise
        assert [line.filament_id for line in loaded.filament_lines] == [two, one]
        assert [line.position for line in loaded.filament_lines] == [1, 5]
        assert [line.name_snapshot for line in loaded.supply_lines] == ["Caja", "Imán 10 mm"]
        assert [line.position for line in loaded.supply_lines] == [1, 7]


def test_decimal_warning_is_filtered():
    # AC-DB-03: the exact SQLAlchemy message is ignored by `filterwarnings`.
    message = (
        "Dialect sqlite+pysqlite does *not* support Decimal objects natively, "
        "and SQLAlchemy must convert from floating point - rounding errors and "
        "other issues may occur."
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.warn(message, SAWarning)
    assert caught == []


def test_largest_stored_value_fits_32_bit_integer():
    # §1.3 *Integer range*: every input at its §1.2/§3.1 maximum, exact arithmetic;
    # 16 filament lines (D26) and 10 supply lines x 100 x 1.000.000 (D27).
    grams, minutes, kwh, lines = Fraction(5000), 20160, 10_000, 16
    hours = Fraction(minutes, 60)
    filament = lines * grams / 1000 * PRICE_PER_KG_MAX
    energy = Fraction(POWER_WATTS_MAX, 1000) * hours * kwh
    wear = hours * WEAR_COST_PER_HOUR_MAX
    assert (filament, energy, wear) == (160_000_000, 33_600_000, 33_600_000)
    production_cost = math.ceil(filament + energy + wear)
    supplies_cost = 10 * 100 * 1_000_000
    price_4x = production_cost * 4 + supplies_cost
    assert production_cost == 227_200_000
    assert price_4x == 1_908_800_000
    assert price_4x <= 2_147_483_647


def test_inspector_sees_autoincrement(engine):
    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        sql = conn.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE name = 'print_jobs'"
        ).scalar()
    assert "AUTOINCREMENT" in sql
    assert inspect(engine).get_unique_constraints("users")[0]["column_names"] == ["username"]


@pytest.mark.parametrize("model", MODELS)
def test_models_share_the_base(model):
    assert issubclass(model, Base)
