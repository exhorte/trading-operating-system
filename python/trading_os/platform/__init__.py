"""Strategy platform (ADR 0046): hosts, versions, tests and runs strategies on one Risk Engine.

* ``platform.engine`` — the ONLY boundary with NautilusTrader v2 (ADR 0050): instrument conversion, risk gate, backtests, manifests.
* ``platform.sdk`` — ``TradingOsStrategy``, the base class every strategy inherits: the strategy says where to enter and where to be
  protected, Trading OS says how much.

Nothing outside these two packages (and strategies themselves) may import ``nautilus_trader``; an architecture test enforces it.
"""
