"""Hypothesis H4 of docs/strategy-platform/13 §13: a transaction can take a privilege role (``SET LOCAL ROLE``) and a custom setting on a
pooled connection, and the connection is the owner's again afterwards — the mechanism the API will use for an agent's request (ADR 0052).
"""

from __future__ import annotations

import pytest
from psycopg import errors

from trading_os.infrastructure.database.pool import Database

pytestmark = pytest.mark.db


async def test_a_role_and_a_setting_hold_for_one_transaction_only(fresh_database_url: str) -> None:
    db = Database(fresh_database_url, min_size=1, max_size=1)  # one connection: the same one is reused
    await db.open()
    try:
        owner = await db.fetch_value("SELECT current_user")
        async with db.transaction(role="tradingos_agent", settings={"tradingos.principal_id": "agent:a1"}) as conn:
            row = await (
                await conn.execute("SELECT current_user AS u, current_setting('tradingos.principal_id', true) AS p")
            ).fetchone()
            assert row == {"u": "tradingos_agent", "p": "agent:a1"}
            with pytest.raises(errors.InsufficientPrivilege):
                await conn.execute("SELECT * FROM accounts")  # the role's limits apply inside the transaction
        assert await db.fetch_value("SELECT current_user") == owner
        assert await db.fetch_value("SELECT current_setting('tradingos.principal_id', true)") in ("", None)
        assert await db.fetch_value("SELECT count(*) FROM accounts") == 0  # the owner's rights are back
    finally:
        await db.close()


async def test_a_role_or_a_setting_name_that_is_not_one_is_refused_before_sql(fresh_database_url: str) -> None:
    db = Database(fresh_database_url, min_size=1, max_size=1)
    await db.open()
    try:
        with pytest.raises(ValueError, match="not a role name"):
            async with db.transaction(role="tradingos_agent; DROP TABLE accounts"):
                pass
        with pytest.raises(ValueError, match="not a custom setting name"):
            async with db.transaction(settings={"role": "postgres"}):
                pass
    finally:
        await db.close()
    with pytest.raises(ValueError, match="not a role name"):
        Database(fresh_database_url, role="Robert'); --")
