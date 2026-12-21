"""`print_jobs`, `print_job_filaments` and `print_job_supplies` tables (spec §3.1, D26, D27).

The job keeps the printer snapshots (name, power, spare parts `R`, useful
life `L`), `kwh_cost_snapshot` and `error_margin_percent_snapshot`; each
filament line keeps its own filament snapshots (§4.2 *Production group*);
each supply line keeps its name and unit cost snapshots (§4.2 *Snapshot
groups*). The two labour items (D30) are inputs, not snapshots. Money inputs
and snapshots are whole ARS in `Integer` columns; the computed costs and
tiers are `BigInteger` (D29, D30, §1.3 *Integer range*). A filament line's
`grams_used` is the only `Numeric`.

`part_name_key` (D31) is `sort_key(part_name)`, set by a `@validates` hook
whenever `part_name` is assigned; the job list searches and sorts by it.
Four indexes serve the list's sorts and filters (§3.1, migration `0008`).
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from printlog.models import Base
from printlog.models.types import UTCDateTime
from printlog.services.sorting import sort_key


class PrintJob(Base):
    __tablename__ = "print_jobs"
    __table_args__ = (
        Index("ix_print_jobs_printed_at_id", "printed_at", "id"),
        Index("ix_print_jobs_total_cost", "total_cost"),
        Index("ix_print_jobs_part_name_key", "part_name_key"),
        Index("ix_print_jobs_printer_id", "printer_id"),
        # SQLite never reuses the id of a deleted job.
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    part_name: Mapped[str] = mapped_column(String(150), nullable=False)
    # `Text`: folding can make it longer than `part_name` (`ß` -> `ss`).
    part_name_key: Mapped[str] = mapped_column(Text, nullable=False)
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
    printer_spare_parts_cost_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    printer_useful_life_hours_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    kwh_cost_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    error_margin_percent_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    # Labour items (D30): mode `None` (No), `"fixed"` or `"hourly"`; only the
    # value columns of the mode are set.
    design_mode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    design_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    design_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    design_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    postprocess_mode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    postprocess_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    postprocess_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    postprocess_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    production_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    supplies_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    labour_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_cost: Mapped[int] = mapped_column(BigInteger, nullable=False)
    price_2x: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    price_3x: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    price_4x: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    price_5x: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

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

    @validates("part_name")
    def _set_part_name_key(self, _key: str, value: str) -> str:
        self.part_name_key = sort_key(value)
        return value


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
