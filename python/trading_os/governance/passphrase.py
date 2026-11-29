"""The owner's passphrase (Exhorte's decision of 2026-11-28; docs/strategy-platform/19 §4.2).

Hashed with ``hashlib.scrypt`` — a memory-hard key-derivation function from the standard library (OpenSSL): no cryptography is written
here, and no dependency is added. The stored form carries its own parameters, ``scrypt$<n>$<r>$<p>$<salt>$<digest>`` (base64), so they
can be raised later without invalidating an existing passphrase. Comparison is constant-time. The passphrase itself is never logged,
never stored, never returned.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from trading_os.shared.errors import ValidationFailed

N, R, P = 2**15, 8, 1  # ≈ 32 MiB and ≈ 0.1 s per check on this machine
SALT_BYTES = 16
DIGEST_BYTES = 32
MIN_LENGTH = 12
_MAX_MEMORY = 64 * 1024 * 1024


class WeakPassphrase(ValidationFailed):
    code = "passphrase_too_weak"


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _derive(passphrase: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=_MAX_MEMORY, dklen=DIGEST_BYTES)


def check_new_passphrase(passphrase: str) -> None:
    if len(passphrase) < MIN_LENGTH:
        raise WeakPassphrase(f"a passphrase has at least {MIN_LENGTH} characters")
    if len(set(passphrase)) < 4:
        raise WeakPassphrase("a passphrase is not one character repeated")


def hash_passphrase(passphrase: str, *, n: int = N, r: int = R, p: int = P) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    return f"scrypt${n}${r}${p}${_b64(salt)}${_b64(_derive(passphrase, salt, n, r, p))}"


def verify_passphrase(passphrase: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = _derive(passphrase, base64.b64decode(salt), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)
