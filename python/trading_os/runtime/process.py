"""Process-level helpers shared by the processes the platform runs (docs/strategy-platform/14 §3.1).

Today: lowering a worker's own priority, so that research never competes on equal terms with the core during trading (risk A2.6 of
docs/strategy-platform/04). Spawning and killing process trees joins this module when the strategy hosts need it (lot G1); the MT5
transport keeps its own until then.
"""

from __future__ import annotations

import logging
import os
import sys

logger = logging.getLogger(__name__)

BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


def lower_own_priority() -> bool:
    """Windows: ``BELOW_NORMAL_PRIORITY_CLASS``; elsewhere: ``nice`` +10. True when the change was made."""
    try:
        if sys.platform == "win32":
            import ctypes

            kernel32 = ctypes.windll.kernel32
            return bool(kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS))
        os.nice(10)
        return True
    except (OSError, AttributeError) as error:
        logger.warning("could not lower the process priority: %s", error)
        return False
