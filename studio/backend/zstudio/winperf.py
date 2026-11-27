"""Windows 11 power throttling (EcoQoS) opt-out for the engine processes.

Windows may run processes that own no window at reduced efficiency (E-cores, lower clocks). The engine's
weight-copy thread is CPU bound, so throttling makes the RAM -> GPU copies several times slower. This module tells
Windows, per process, that the process must not be throttled (SetProcessInformation / ProcessPowerThrottling with
the control bits set and the state bits cleared). It changes nothing else and nothing system wide.
"""
from __future__ import annotations

import ctypes
import logging
import os

log = logging.getLogger("zstudio.winperf")

_PROCESS_SET_INFORMATION = 0x0200
_PROCESS_POWER_THROTTLING = 4                 # PROCESS_INFORMATION_CLASS.ProcessPowerThrottling
_EXECUTION_SPEED = 0x1
_IGNORE_TIMER_RESOLUTION = 0x4


class _State(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def disable_throttling(pid: int) -> bool:
    """Opt one process out of power throttling. True when Windows accepted it."""
    if os.name != "nt":
        return False
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(_PROCESS_SET_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            st = _State(1, _EXECUTION_SPEED | _IGNORE_TIMER_RESOLUTION, 0)
            ok = bool(k32.SetProcessInformation(ctypes.c_void_p(h), _PROCESS_POWER_THROTTLING,
                                                ctypes.byref(st), ctypes.sizeof(st)))
            if not ok:
                log.info("SetProcessInformation(%s) failed: %s", pid, ctypes.get_last_error())
            return ok
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    except (OSError, AttributeError) as e:
        log.info("power throttling opt-out unavailable: %s", e)
        return False
