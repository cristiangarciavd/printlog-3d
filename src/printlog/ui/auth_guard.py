"""The per-request session check (spec §1.1 *Authentication & Session Model*).

One check, two layers: `AuthMiddleware` guards page requests on NiceGUI's
app, `@require_user` guards mutating websocket handlers. Both, and `/login`,
call `check_current_session()`: it reads `app.storage.user` on the event loop
and runs only the database part in `starlette.concurrency.run_in_threadpool`.
"""

import functools
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import ParamSpec, TypeVar

from nicegui import app as nicegui_app
from nicegui import ui
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from printlog.config import get_settings
from printlog.database import db_session
from printlog.models import User
from printlog.services import clock
from printlog.ui import messages

logger = logging.getLogger(__name__)

LOGIN_PATH = "/login"
PUBLIC_PREFIXES = ("/login", "/signup", "/api/", "/favicon.ico", "/_nicegui")
SESSION_KEYS = ("user_id", "token_version", "login_at")

P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True)
class StoredSession:
    """The values `app.storage.user` keeps, already parsed."""

    user_id: int
    token_version: int
    login_at: datetime


def is_session_expired(login_at: datetime, now: datetime, minutes: int) -> bool:
    """Absolute expiry: `True` when `now >= login_at + minutes`."""
    return now >= login_at + timedelta(minutes=minutes)


def _parse_login_at(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.endswith("Z"):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def parse_session(stored: Mapping[str, object]) -> StoredSession | None:
    """The parsed session values, or `None` when any is missing or malformed. Never raises."""
    try:
        user_id, token_version = stored.get("user_id"), stored.get("token_version")
        login_at = _parse_login_at(stored.get("login_at"))
    except Exception:  # noqa: BLE001 - storage content is untrusted
        return None
    # `type(...) is int` also rejects `bool`.
    if type(user_id) is not int or type(token_version) is not int or login_at is None:
        return None
    return StoredSession(user_id, token_version, login_at)


def verify_session(session: StoredSession) -> User | None:
    """The database and expiry part of the check (blocking; run off the event loop)."""
    if is_session_expired(session.login_at, clock.now(), get_settings().session_expire_minutes):
        return None
    with db_session() as db:
        user = db.get(User, session.user_id)
    if user is None or user.token_version != session.token_version:
        return None
    return user


def check_session(stored: Mapping[str, object]) -> User | None:
    """The whole check, blocking: the user, or `None` for any failure."""
    session = parse_session(stored)
    return None if session is None else verify_session(session)


async def check_current_session() -> User | None:
    """The check on the current `app.storage.user`; the only DB part runs in a threadpool."""
    session = parse_session(dict(nicegui_app.storage.user))
    if session is None:
        return None
    return await run_in_threadpool(verify_session, session)


class AuthMiddleware(BaseHTTPMiddleware):
    """Redirect every non-public page request without a valid session to `/login`.

    `BaseHTTPMiddleware` only dispatches `http`-scope requests; websocket and
    lifespan scopes pass through untouched.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path.startswith(PUBLIC_PREFIXES):
            return await call_next(request)
        if await check_current_session() is None:
            nicegui_app.storage.user.clear()
            return RedirectResponse(LOGIN_PATH, status_code=303)
        return await call_next(request)


def require_user(
    handler: Callable[P, Awaitable[R]],
) -> Callable[P, Awaitable[R | None]]:
    """Wrap a mutating async UI handler: run it only with a valid session.

    The single wrapper of every mutating handler (spec §1.1 *Instrumentation
    seam*): per-action cross-cutting concerns go here, and nowhere else.
    """

    @functools.wraps(handler)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        if await check_current_session() is None:
            ui.notify(messages.SESSION_EXPIRED, type="warning")
            ui.navigate.to(LOGIN_PATH)
            return None
        return await handler(*args, **kwargs)

    return wrapper
