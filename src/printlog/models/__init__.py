"""SQLAlchemy models (spec §3.1) on one declarative `Base`.

`Base` is defined before the model modules are imported, so each of them can
import it from this package.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from printlog.models.cost_variables import CostVariablesRow  # noqa: E402
from printlog.models.filament import Filament  # noqa: E402
from printlog.models.print_job import PrintJob, PrintJobFilament, PrintJobSupply  # noqa: E402
from printlog.models.printer import Printer  # noqa: E402
from printlog.models.supply import Supply  # noqa: E402
from printlog.models.user import User  # noqa: E402

__all__ = [
    "Base",
    "CostVariablesRow",
    "Filament",
    "PrintJob",
    "PrintJobFilament",
    "PrintJobSupply",
    "Printer",
    "Supply",
    "User",
]
