"""User management (spec §1.1 *Authentication & Session Model*).

The CLI, first-run seeding and the UI tests all create users through
`create_user()`. Error messages are English and never contain the
username or the password.
"""

import re

from argon2 import PasswordHasher
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from printlog.models import User
from printlog.services import clock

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
    """Create a user with an argon2 hash and `token_version = 0`, and commit."""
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
    db.commit()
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
