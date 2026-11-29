"""The two requests that carry the owner's passphrase into the core (ADR 0052). A secret comes in through a ``…Request`` model typed
``SecretStr`` and never goes out: no response of the API carries a passphrase or a token (``tests/architecture/test_invariants.py``)."""

from __future__ import annotations

from pydantic import Field, SecretStr

from trading_os.api.schemas.accounts import SecretRequest


class GestureRequest(SecretRequest):
    op: str = Field(min_length=3, max_length=200, description='"METHOD /api/…/{param}" — the route template of the act')
    target: str = Field(min_length=1, max_length=500, description="the real path of the act")
    payload_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$", description="SHA-256 of the exact bytes of the body to be sent"
    )
    passphrase: SecretStr


class PassphraseChangeRequest(SecretRequest):
    current_passphrase: SecretStr
    new_passphrase: SecretStr
