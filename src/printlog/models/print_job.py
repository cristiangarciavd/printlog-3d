"""`print_jobs`, `print_job_filaments` and `print_job_supplies` tables (spec §3.1, D26, D27).

The job keeps the printer snapshots and `kwh_cost_snapshot`; each filament
line keeps its own filament snapshots (§4.2 *Production group*); each supply
line keeps its name and unit cost snapshots (§4.2 *Snapshot groups*). Money
is whole ARS in `Integer` columns; a filament line's `grams_used` is the only
`Numeric`.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from printlog.models import Base
from printlog.models.types import UTCDateTime


class PrintJob(Base):
    __tablename__ = "print_jobs"
    # SQLite never reuses the id of a deleted job.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    part_name: Mapped[str] = mapped_column(String(150), nullable=False)
    printer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("printers.id"), nullable=False
    )
    print_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    printed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    printer_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    printer_power_watts_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    printer_wear_per_hour_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    kwh_cost_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    production_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    supplies_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    price_2x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_3x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_4x: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    # Always loaded with the job (`selectin`), so a job read by `get_job` /
    # `list_jobs` can be rendered after its session closes (AC-DB-15).
    filament_lines: Mapped[list["PrintJobFilament"]] = relationship(
        back_populates="print_job",
        order_by="PrintJobFilament.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    supply_lines: Mapped[list["PrintJobSupply"]] = relationship(
        back_populates="print_job",
        order_by="PrintJobSupply.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class PrintJobFilament(Base):
    """One filament line of a job: 1 to 16 per job, a filament at most once (D26)."""

    __tablename__ = "print_job_filaments"
    __table_args__ = (
        UniqueConstraint(
            "print_job_id", "position", name="uq_print_job_filaments_job_position"
        ),
        UniqueConstraint(
            "print_job_id", "filament_id", name="uq_print_job_filaments_job_filament"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    print_job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("print_jobs.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    filament_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("filaments.id"), nullable=False
    )
    grams_used: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False)
    filament_label_snapshot: Mapped[str] = mapped_column(String(210), nullable=False)
    filament_material_snapshot: Mapped[str] = mapped_column(String(50), nullable=False)
    filament_color_snapshot: Mapped[str] = mapped_column(String(50), nullable=False)
    filament_brand_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    filament_price_kg_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    print_job: Mapped[PrintJob] = relationship(back_populates="filament_lines")


class PrintJobSupply(Base):
    """One supply line of a job: 0 to 10 per job (D27).

    `supply_id` is `None` for an **Otro** line (name and unit cost as typed);
    a catalog supply appears at most once per job (checked by the service).
    """

    __tablename__ = "print_job_supplies"
    __table_args__ = (
        UniqueConstraint(
            "print_job_id", "position", name="uq_print_job_supplies_job_position"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    print_job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("print_jobs.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    supply_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("supplies.id"), nullable=True
    )
    name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    print_job: Mapped[PrintJob] = relationship(back_populates="supply_lines")
