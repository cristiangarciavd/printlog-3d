"""`print_jobs` table (spec §3.1).

The six `*_snapshot` columns copy the catalog values at capture time (§4.2).
Money is whole ARS in `Integer` columns; `grams_used` is the only `Numeric`.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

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
    filament_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("filaments.id"), nullable=False
    )
    grams_used: Mapped[Decimal] = mapped_column(Numeric(10, 1), nullable=False)
    print_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    printed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    printer_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    filament_label_snapshot: Mapped[str] = mapped_column(String(210), nullable=False)
    filament_price_kg_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    printer_power_watts_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    printer_wear_per_hour_snapshot: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    kwh_cost_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    production_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    price_2x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_3x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_4x: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
