"""Application settings (spec §1.1 *Settings access*, §1.2).

`PRINTLOG_HOME` is read only from the process environment, because it locates
`.env`. Every relative path setting is resolved against it.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from printlog.schemas.types import Money, TrimmedStr

MIN_SECRET_LENGTH = 32


def default_home() -> Path:
    """The repository root, computed from the package location (editable install)."""
    return Path(__file__).resolve().parents[2]


def get_home() -> Path:
    """`PRINTLOG_HOME` from the environment, else `default_home()`."""
    value = os.environ.get("PRINTLOG_HOME")
    return Path(value).resolve() if value else default_home()


def nicegui_storage_path(home: Path) -> Path:
    """Where NiceGUI keeps `app.storage` data. Must not import `nicegui`."""
    return home / ".nicegui"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    # Always passed explicitly by `get_settings()`, so a `PRINTLOG_HOME` line in
    # `.env` is never used.
    printlog_home: Path = Field(default_factory=get_home)

    database_url: str = "sqlite:///data/printlog.db"
    secret_key: str | None = None
    storage_secret: str | None = None
    host: str = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    session_expire_minutes: int = Field(default=1440, ge=1, le=43200)
    upload_dir: Path = Path("data/uploads")
    default_kwh_cost: Annotated[Money, Field(le=10000)] = 150
    business_name: Annotated[TrimmedStr, Field(min_length=1, max_length=100)] = (
        "3D Print Studio"
    )
    timezone: str = "America/Argentina/Mendoza"
    # D25: **Crear usuario** on `/login` and the public `/signup` page.
    allow_signup: bool = True

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"TIMEZONE {value!r} is not a known IANA time zone") from None
        return value

    @model_validator(mode="after")
    def _resolve_paths(self) -> "Settings":
        if not self.upload_dir.is_absolute():
            self.upload_dir = self.printlog_home / self.upload_dir
        url = make_url(self.database_url)
        database = url.database
        if (
            url.get_backend_name() == "sqlite"
            and database
            and database != ":memory:"
            and not database.startswith("file:")
            and not Path(database).is_absolute()
        ):
            resolved = url.set(database=str(self.printlog_home / database))
            self.database_url = resolved.render_as_string(hide_password=False)
        return self

    def require_web_secrets(self) -> None:
        """Raise `ValueError` unless both web secrets have at least 32 characters.

        Only the web startup calls this; the CLI does not need the secrets.
        """
        missing = [
            name
            for name, value in (
                ("SECRET_KEY", self.secret_key),
                ("STORAGE_SECRET", self.storage_secret),
            )
            if not value or len(value) < MIN_SECRET_LENGTH
        ]
        if missing:
            raise ValueError(
                f"{', '.join(missing)} must be set to at least "
                f"{MIN_SECRET_LENGTH} characters"
            )


@lru_cache
def get_settings() -> Settings:
    home = get_home()
    return Settings(printlog_home=home, _env_file=home / ".env")
