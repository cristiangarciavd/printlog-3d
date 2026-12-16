"""AC-DB-03, AC-DB-04, AC-DB-05 and the §1.3 Integer range check."""

import math
import warnings
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
from sqlalchemy import Integer, Numeric, inspect, select
from sqlalchemy.exc import SAWarning
from sqlalchemy.orm import Session

from printlog.models import Base, Filament, PrintJob, Printer, Supply, User
from printlog.models.types import UTCDateTime
from printlog.schemas.filament import PRICE_PER_KG_MAX
from printlog.schemas.printer import POWER_WATTS_MAX, WEAR_COST_PER_HOUR_MAX

MODELS = [User, Printer, Filament, PrintJob, Supply]
NULLABLE = {"price_2x", "price_3x", "price_4x", "failure_reason", "image_path", "notes"}
INTEGER_MONEY = {
    "price_per_kg", "wear_cost_per_hour", "production_cost",
    "price_2x", "price_3x", "price_4x",
    "filament_price_kg_snapshot", "printer_power_watts_snapshot",
    "printer_wear_per_hour_snapshot", "kwh_cost_snapshot", "unit_cost",
}
NOW = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)


def _columns():
    return [(model, column) for model in MODELS for column in model.__table__.columns]


def test_one_base_five_tables():
    assert set(Base.metadata.tables) == {"users", "printers", "filaments", "print_jobs", "supplies"}


def test_column_types():
    # AC-DB-05
    numeric = [c.name for _, c in _columns() if isinstance(c.type, Numeric)]
    assert numeric == ["grams_used"]
    grams = PrintJob.__table__.c.grams_used.type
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
        ("print_jobs", "filament_label_snapshot"): 210,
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
    assert targets == {"printers.id", "filaments.id"}
    snapshots = {c.name for c in table.columns if c.name.endswith("_snapshot")}
    assert len(snapshots) == 6
    assert {"printed_at", "updated_at"} <= set(table.columns.keys())


def _job(printer, filament, **overrides):
    values = dict(
        part_name="Soporte", printer_id=printer.id, filament_id=filament.id,
        grams_used=Decimal("27.2"), print_time_minutes=90, status="OK",
        printed_at=NOW, printer_name_snapshot=printer.name,
        filament_label_snapshot=f"{filament.material} {filament.color} ({filament.brand})",
        filament_price_kg_snapshot=filament.price_per_kg,
        printer_power_watts_snapshot=printer.power_watts,
        printer_wear_per_hour_snapshot=printer.wear_cost_per_hour,
        kwh_cost_snapshot=150, production_cost=659, price_2x=1318, price_3x=1977,
        price_4x=2636, created_at=NOW, updated_at=NOW,
    )
    values.update(overrides)
    return PrintJob(**values)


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
        assert len(job.filament_label_snapshot) == 204
        db.add(job)
        db.commit()
        label = job.filament_label_snapshot
        job_id = job.id
    with Session(engine) as db:
        stored = db.get(PrintJob, job_id)
        assert stored.grams_used == Decimal("27.2")
        assert isinstance(stored.grams_used, Decimal)
        assert str(stored.grams_used) == "27.2"
        assert stored.filament_label_snapshot == label
        assert stored.printed_at == NOW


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
    # §1.3 *Integer range*: every input at its §1.2/§3.1 maximum, exact arithmetic.
    grams, minutes, kwh = Fraction(5000), 20160, 10_000
    hours = Fraction(minutes, 60)
    filament = grams / 1000 * PRICE_PER_KG_MAX
    energy = Fraction(POWER_WATTS_MAX, 1000) * hours * kwh
    wear = hours * WEAR_COST_PER_HOUR_MAX
    assert (filament, energy, wear) == (10_000_000, 33_600_000, 33_600_000)
    production_cost = math.ceil(filament + energy + wear)
    price_4x = production_cost * 4
    assert production_cost == 77_200_000
    assert price_4x == 308_800_000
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
