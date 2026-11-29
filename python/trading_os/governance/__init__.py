"""Governance (ADR 0052; docs/strategy-platform/19 §2 to §4): who may do what, and the proof that a human wanted it.

* ``capabilities`` — the catalogue of capabilities and the agents' deny list (held in the database too, migration 0009);
* ``principals``  — who is calling (the cockpit's human, an agent, a service), what a call requires, the database role it runs under;
* ``passphrase``  — the owner's passphrase, hashed with scrypt (Exhorte's decision of 2026-11-28: the passphrase alone);
* ``tokens``      — agents' capability tokens: random secrets, of which only the SHA-256 is kept;
* ``service``     — the owner-only access to the ``governance`` schema: tokens, passphrase, gestures and their single use.

The kernel's risk rules and the deployments' authorizations are not here: they belong to their contexts, which this package protects.
"""
