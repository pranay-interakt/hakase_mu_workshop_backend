"""Passwords, tokens and join codes, with the standard library only."""

from __future__ import annotations

import hashlib
import hmac
import secrets

#: No 0/O, 1/I/L, 5/S or 8/B: a code read off a projector is typed right.
CODE_ALPHABET = "ACDEFGHJKMNPQRTUVWXYZ234679"
CODE_LENGTH = 6

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def clean_code(raw: str) -> str:
    """What a student typed, as a code: capitals, no spaces or dashes."""
    return "".join(ch for ch in raw.upper() if ch.isalnum())[:12]


def clean_name(raw: str) -> str:
    """Spaces collapsed, at most 40 characters, no control characters."""
    text = "".join(ch for ch in raw if ch.isprintable())
    return " ".join(text.split())[:40]
