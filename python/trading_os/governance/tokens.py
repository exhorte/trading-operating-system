"""Capability tokens of agents and services (ADR 0052 §7).

A token is 256 random bits, shown **once** when it is issued and never stored: the database keeps its SHA-256 (a secret of that entropy
needs no salt, and its digest is what a request is looked up by). The prefix ``tosa_`` lets the access guard tell an agent's token from
the cockpit's without trying the database for every request, and lets a secret scanner recognise a leaked one.
"""

from __future__ import annotations

import hashlib
import secrets

AGENT_TOKEN_PREFIX = "tosa_"


def new_token() -> str:
    return AGENT_TOKEN_PREFIX + secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def looks_like_a_token(value: str | None) -> bool:
    return value is not None and value.startswith(AGENT_TOKEN_PREFIX) and len(value) > len(AGENT_TOKEN_PREFIX) + 20
