"""`printers` table (spec §3.1)."""

from datetime import datetime

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from printlog.models import Base
from printlog.models.types import UTCDateTime


class Printer(Base):
    __tablename__ = "printers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    power_watts: Mapped[int] = mapped_column(Integer, nullable=False)
    # `R` and `L` (decision D30): the wear per hour is `R / L`, derived, never stored.
    spare_parts_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    useful_life_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
