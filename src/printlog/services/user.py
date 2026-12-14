"""User management (spec §1.1 *Authentication & Session Model*).

The CLI, first-run seeding, the `/signup` page (D25) and the UI tests all
create users through `create_user()`; the `/account` page (D25) calls `rename_user()` and
`change_password()`. Error messages are English and never contain the
username or the password; logs carry the user id only.
"""

import logging
import re

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from printlog.models import User
from printlog.services import clock

logger = logging.getLogger(__name__)

USERNAME_PATTERN = re.compile(r"[a-z0-9._-]{3,50}")
MIN_PASSWORD_LENGTH = 10

password_hasher = PasswordHasher()


class UserError(Exception):
    """Base class of the user-service errors."""


class InvalidUsernameError(UserError):
    def __init__(self) -> None:
        super().__init__(
            "Username must be 3 to 50 characters: lowercase letters, digits, '.', '_' or '-'"
        )


class InvalidPasswordError(UserError):
    def __init__(self) -> None:
        super().__init__(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")


class UserExistsError(UserError):
    def __init__(self) -> None:
        super().__init__("A user with that username already exists")


class UserNotFoundError(UserError):
    def __init__(self) -> None:
        super().__init__("No user with that username exists")


class WrongPasswordError(UserError):
    def __init__(self) -> None:
        super().__init__("The current password is not correct")


def normalize_username(username: str) -> str:
    """Trim and lowercase; raise `InvalidUsernameError` unless it matches the rules."""
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise InvalidUsernameError()
    return normalized


def check_password(password: str) -> None:
    """At least 10 characters (not bytes); passwords are never trimmed."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidPasswordError()


def get_by_username(db: Session, username: str) -> User | None:
    """Case-insensitive lookup of an already normalized username."""
    return db.scalar(select(User).where(func.lower(User.username) == username))


def has_users(db: Session) -> bool:
    return db.scalar(select(User.id).limit(1)) is not None


def create_user(db: Session, username: str, password: str) -> User:
    """Create a user with an argon2 hash and `token_version = 0`, and commit.

    A name taken by another user (any case, also under a race on the unique
    constraint) raises `UserExistsError`. Blocking (argon2).
    """
    normalized = normalize_username(username)
    check_password(password)
    if get_by_username(db, normalized) is not None:
        raise UserExistsError()
    user = User(
        username=normalized,
        hashed_password=password_hasher.hash(password),
        token_version=0,
        created_at=clock.now(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # another session created the same name meanwhile
        db.rollback()
        raise UserExistsError() from None
    return user


def set_password(db: Session, username: str, password: str) -> User:
    """Store a new hash and increment `token_version` (revokes every session), and commit."""
    normalized = normalize_username(username)
    check_password(password)
    user = get_by_username(db, normalized)
    if user is None:
        raise UserNotFoundError()
    user.hashed_password = password_hasher.hash(password)
    user.token_version += 1
    db.commit()
    return user


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFoundError()
    return user


def rename_user(db: Session, user_id: int, new_username: str) -> bool:
    """Store a new username (same rules as the CLI) and commit; `False` if it is unchanged.

    Sessions are keyed by `user_id`, so every session stays valid. A name taken
    by another user (any case, also under a race on the unique constraint)
    raises `UserExistsError`.
    """
    normalized = normalize_username(new_username)
    user = _get_user(db, user_id)
    if user.username == normalized:
        return False
    other = get_by_username(db, normalized)
    if other is not None and other.id != user.id:
        raise UserExistsError()
    user.username = normalized
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise UserExistsError() from None
    logger.info("Renamed user %s", user_id)
    return True


def change_password(db: Session, user_id: int, current: str, new: str) -> int:
    """Check `current`, store a hash of `new`, increment `token_version`, commit.

    Returns the new `token_version`, so the caller keeps its own session; every
    other session of the user is revoked. Passwords are never trimmed; `new`
    may equal `current`. Blocking (argon2): run it off the event loop.
    """
    check_password(new)
    user = _get_user(db, user_id)
    try:
        password_hasher.verify(user.hashed_password, current)
    except (Argon2Error, InvalidHashError):
        logger.info("Password change refused for user %s: wrong current password", user_id)
        raise WrongPasswordError() from None
    user.hashed_password = password_hasher.hash(new)
    user.token_version += 1
    db.commit()
    logger.info("Changed password of user %s", user_id)
    return user.token_version
