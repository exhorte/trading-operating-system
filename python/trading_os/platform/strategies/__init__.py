"""The strategy registry (lot D1; docs/strategy-platform/15 §6.2, 16 §4.1): strategies, their immutable versions, their configurations
and the status history of each version, on the ``research`` schema of migration 0007.

* ``artifacts`` — a strategy folder becomes an immutable artifact; its manifest is read and its parameter schema extracted in a child
  process (a strategy's code never runs in the core);
* ``repository`` — the SQL, run under the caller's database role (an agent's statements meet the database's own rules);
* ``lifecycle`` — which status follows which, and who may record it;
* ``registry`` — the service the API and the command line call.
"""
