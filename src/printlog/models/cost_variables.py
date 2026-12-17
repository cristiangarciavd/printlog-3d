"""`cost_variables` table (spec §3.1 `cost_variables`, decision D30).

One row with `id = 1`: the kWh price, the error margin and the labour rate
every job uses when it captures its snapshots (§4.2).
"""

from datetime import datetime

from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, mapped_column

from printlog.models import Base
from printlog.models.types import UTCDateTime


class CostVariablesRow(Base):
    __tablename__ = "cost_variables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kwh_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    error_margin_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    labour_rate_per_hour: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
