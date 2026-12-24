"""Approver accounts: passwords, sessions and the limit on guessing.

- A password is stored as scrypt over a random salt, never as the password itself.
- A session is a random token in a cookie. The database stores only its hash, so a copy
  of the database cannot be used to log in.
- Login is limited per address and account: ten failures a minute. The count lives in the
  process, so it starts again at a restart, which is acceptable for a limit on guessing.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import deque

import psycopg

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
SESSION_COOKIE = "fde_session"
LOGIN_FAILURES_PER_MINUTE = 10


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str | None) -> bool:
    """False for an account with no password, and in the same time as a wrong password."""
    if not stored:
        # Spend the same effort, so that the response time does not reveal which
        # accounts have no password.
        hashlib.scrypt(
            password.encode("utf-8"), salt=b"x" * 16, n=SCRYPT_N, r=SCRYPT_R, p=1, dklen=32
        )
        return False
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=_unb64(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(_unb64(digest)),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(computed, _unb64(digest))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.encode("ascii"))


# ------------------------------------------------------------------------ sessions


def open_session(conn: psycopg.Connection, approver_id: int, hours: int) -> str:
    """Create a session and return the token to put in the cookie."""
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    conn.execute(
        "INSERT INTO sessions (token_hash, approver_id, expires_at)"
        " VALUES (%s, %s, now() + %s * interval '1 hour')",
        (_token_hash(token), approver_id, hours),
    )
    return token


def close_session(conn: psycopg.Connection, token: str | None) -> None:
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_token_hash(token),))


def approver_for_session(conn: psycopg.Connection, token: str | None) -> dict | None:
    """The approver behind a session token, or None when there is no live session."""
    if not token:
        return None
    row = conn.execute(
        "SELECT a.approver_id, a.email, a.name, a.tenants"
        " FROM sessions s JOIN approvers a ON a.approver_id = s.approver_id"
        " WHERE s.token_hash = %s AND s.expires_at > now() AND a.is_active",
        (_token_hash(token),),
    ).fetchone()
    return dict(row) if row else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------ guessing


class LoginThrottle:
    """Allow a few failures per minute per key, then refuse for the rest of the minute."""

    def __init__(self, limit: int = LOGIN_FAILURES_PER_MINUTE, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self.failures: dict[str, deque[float]] = {}
        self._now = time.monotonic

    def allowed(self, key: str) -> bool:
        recent = self.failures.get(key)
        if not recent:
            return True
        self._prune(key)
        return len(self.failures.get(key, ())) < self.limit

    def failed(self, key: str) -> None:
        self.failures.setdefault(key, deque()).append(self._now())

    def _prune(self, key: str) -> None:
        recent = self.failures.get(key)
        if recent is None:
            return
        cutoff = self._now() - self.window
        while recent and recent[0] < cutoff:
            recent.popleft()
        if not recent:
            del self.failures[key]
