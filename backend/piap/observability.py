"""Process-local health counters and an administrator-only operational snapshot."""
from collections import Counter
from ctypes import Structure, byref, c_size_t, c_ulong, sizeof
import json
from logging import getLogger
import os
from pathlib import Path
from threading import Lock
from time import monotonic, process_time

from fastapi import APIRouter

from piap.db import engine, settings

router = APIRouter(prefix="/api", tags=["Operations"])
lock = Lock()
counts = Counter()
latency = Counter()
started = monotonic()
logger = getLogger("uvicorn.error")


def record(request, status, elapsed):
    group = f"{status // 100}xx"
    with lock:
        counts[group] += 1
        for limit in (10, 50, 100, 250, 500, 1000, 2500, 5000):
            if elapsed <= limit:
                latency[limit] += 1
    if settings.piap_request_logs:
        logger.info("%s", json.dumps({
            "event": "api_request", "method": request.method, "status": status,
            "route": getattr(request.scope.get("route"), "path", "unmatched"),
            "request_id": str(request.state.correlation_id), "duration_ms": round(elapsed, 2),
        }))


def resident_memory():
    if os.name == "nt":
        from ctypes import POINTER, windll
        from ctypes.wintypes import BOOL, DWORD, HANDLE

        class ProcessMemory(Structure):
            _fields_ = [("size", c_ulong), ("faults", c_ulong), ("peak", c_size_t),
                        ("resident", c_size_t), ("unused", c_size_t * 6)]

        stats = ProcessMemory()
        stats.size = sizeof(stats)
        get_process = windll.kernel32.GetCurrentProcess
        get_process.restype = HANDLE
        memory_info = windll.kernel32.K32GetProcessMemoryInfo
        memory_info.argtypes = (HANDLE, POINTER(ProcessMemory), DWORD)
        memory_info.restype = BOOL
        if memory_info(get_process(), byref(stats), stats.size):
            return stats.resident
    else:
        try:
            return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            pass
    return None


def retained_backup_status():
    path = settings.piap_backup_status
    if not path:
        return {"state": "unconfigured"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"state": data["state"] if data["state"] in ("ok", "failed") else "unknown",
                "updated_at": data["updated_at"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"state": "unavailable"}


@router.get("/operations/status")
def operational_status():
    with lock:
        requests = dict(counts)
        buckets = dict(sorted(latency.items()))
    total = sum(requests.values())
    uptime = monotonic() - started
    pool = engine.pool
    return {
        "uptime_seconds": round(uptime, 2), "cpu_seconds": round(process_time(), 3),
        "resident_bytes": resident_memory(), "requests": requests,
        "server_error_rate": requests.get("5xx", 0) / total if total else 0.0,
        "latency_ms_le": buckets,
        "database_pool": {"size": pool.size(), "checked_out": pool.checkedout(),
                          "overflow_connections": max(pool.overflow(), 0)},
        "artifacts": {"forecast": bool(settings.forecast_artifact and settings.forecast_artifact.is_file()),
                      "demand": bool(settings.demand_artifact and settings.demand_artifact.is_file())},
        "backup": retained_backup_status(),
    }
