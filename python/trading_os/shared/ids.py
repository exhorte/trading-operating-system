"""Identifier helpers. Ids are opaque strings; the prefix only helps a human reading a log.

Two forms live side by side:

* the core's historical ids, ``cmd-3f2a9c1d7b4e`` (``new_id``) — unchanged, the execution journal is full of them;
* the platform's ids (docs/strategy-platform/15 §0), ``job_01JD3X…`` (``new_platform_id``): a prefix and a ULID — 48 bits of
  milliseconds then 80 random bits, in Crockford's base 32 — so that they sort by creation time in a listing or an index. Two ids of
  the same millisecond sort randomly between themselves; nothing relies on more than that.
"""

from __future__ import annotations

import os
import re
import time
import uuid

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_PREFIX = re.compile(r"^[a-z][a-z0-9]{1,11}$")


def new_id(prefix: str) -> str:
    """``cmd-3f2a9c1d7b4e`` — 12 hex chars of a random UUID, prefixed."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def new_command_id() -> str:
    """Idempotency key of an execution command (one id ⇒ at most one execution)."""
    return new_id("cmd")


def new_ulid(*, now_ms: int | None = None, randomness: bytes | None = None) -> str:
    """26 characters: 10 for the time in milliseconds since the epoch, 16 for 80 random bits."""
    ms = int(time.time() * 1000) if now_ms is None else now_ms
    if not 0 <= ms < 1 << 48:
        raise ValueError("a ULID time is 48 bits of milliseconds")
    noise = os.urandom(10) if randomness is None else randomness
    if len(noise) != 10:
        raise ValueError("a ULID carries 80 random bits")
    value = (ms << 80) | int.from_bytes(noise, "big")
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 0x1F])
        value >>= 5
    return "".join(reversed(chars))


def new_platform_id(prefix: str) -> str:
    """``job_01JD3X…`` — a short lowercase prefix (``job``, ``ver``, ``run``, ``dep``…), an underscore, a ULID."""
    if not _PREFIX.match(prefix):
        raise ValueError(f"an id prefix is 2 to 12 lowercase letters or digits: {prefix!r}")
    return f"{prefix}_{new_ulid()}"
