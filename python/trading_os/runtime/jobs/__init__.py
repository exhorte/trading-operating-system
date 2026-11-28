"""The platform's work queue (ADR 0051 §4; contract: docs/strategy-platform/15 §1.1 and §3): long work runs in workers, not in the
core. PostgreSQL is the queue (``research.job``, migration 0008); there is no message broker.

* ``kinds``  — what a job of each kind carries and returns (validated on the way in and on the way out);
* ``queue``  — enqueue, claim under a lease, heartbeat, succeed, fail, cancel;
* ``worker`` — the loop of a worker process: claim, run the handler, renew the lease, record the outcome;
* ``quiet_window`` — hours during which heavy kinds are not claimed (real trading must not be slowed by research).
"""
