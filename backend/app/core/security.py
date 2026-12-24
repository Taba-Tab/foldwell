"""Passwords, tokens and the pseudonym of a visitor."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.settings import get_settings

hasher = PasswordHasher()  # Argon2id with the values the library recommends
# Checked when the email is unknown, so both cases take the same time.
_DECOY = hasher.hash(secrets.token_urlsafe(16))
# Without letters and numbers that look alike
READABLE = "23456789abcdefghjkmnpqrstuvwxyz"


def hash_password(password: str) -> str:
    return hasher.hash(password)


def password_matches(stored: str, password: str) -> bool:
    try:
        return hasher.verify(stored or _DECOY, password) and bool(stored)
    except VerifyMismatchError, InvalidHashError:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_code(length: int = 14) -> str:
    """For addresses of plans and bookings. 14 characters are 69 bits, so nobody finds one by trying."""
    return "".join(secrets.choice(READABLE) for _ in range(length))


def digest(token: str) -> str:
    """Only a digest is stored, so a copy of the database contains no usable session or link."""
    return hashlib.sha256(token.encode()).hexdigest()


def keyed_hash(text: str) -> str:
    key = get_settings().secret_key.get_secret_value().encode()
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def pseudonym(address: str) -> str:
    """Stands for the address of a visitor in the limits. The address itself is never stored."""
    return keyed_hash("visitor:" + address)[:32]


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def cookie_name() -> str:
    """With the prefix __Host- a browser only accepts the cookie over HTTPS and from exactly this address."""
    return "__Host-foldwell" if get_settings().cookie_secure else "foldwell_session"
