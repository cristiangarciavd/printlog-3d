"""Credential checks and session values (spec §1.1 *Authentication & Session Model*).

Used by `/login` and the per-request check (M1.2b). Every failure looks the
same to the caller: `authenticate()` returns `None`.
"""

from datetime import UTC

from argon2.exceptions import Argon2Error, InvalidHashError
from sqlalchemy.orm import Session

from printlog.models import User
from printlog.services import clock, user as user_service


def authenticate(db: Session, username: str, password: str) -> User | None:
    """The user if the credentials match, else `None` (argon2 errors never escape)."""
    try:
        normalized = user_service.normalize_username(username)
    except user_service.InvalidUsernameError:
        return None
    found = user_service.get_by_username(db, normalized)
    if found is None:
        return None
    try:
        user_service.password_hasher.verify(found.hashed_password, password)
    except (Argon2Error, InvalidHashError):
        return None
    return found


def session_values(user: User) -> dict[str, object]:
    """What `app.storage.user` keeps: `login_at` is UTC ISO 8601 ending in `Z`."""
    login_at = clock.now().astimezone(UTC).isoformat().replace("+00:00", "Z")
    return {"user_id": user.id, "token_version": user.token_version, "login_at": login_at}
