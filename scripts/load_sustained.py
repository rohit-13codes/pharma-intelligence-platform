"""Run a paced mixed workload against a disposable loopback API."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import math
from pathlib import Path
from statistics import median
from threading import Event
from time import perf_counter

import httpx


def free_memory():
    import os

    if os.name == "nt":
        from ctypes import Structure, byref, c_ulong, c_ulonglong, sizeof, windll

        class MemoryStatus(Structure):
            _fields_ = [("length", c_ulong), ("load", c_ulong), ("physical", c_ulonglong),
                        ("available", c_ulonglong), ("remaining", c_ulonglong * 5)]

        state = MemoryStatus()
        state.length = sizeof(state)
        if windll.kernel32.GlobalMemoryStatusEx(byref(state)):
            return state.available
    return None


def summary(samples):
    times = sorted(duration for _, duration in samples)
    return {"count": len(times), "errors": sum(status != 200 for status, _ in samples),
            "p50_ms": round(median(times), 2), "p95_ms": round(times[math.ceil(len(times) * .95) - 1], 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("credentials", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clients", type=int, choices=(5, 10, 25, 50), required=True)
    parser.add_argument("--seconds", type=int, choices=range(15, 601), required=True)
    args = parser.parse_args()
    origin = httpx.URL(args.origin)
    if origin.scheme != "http" or origin.host != "127.0.0.1" or origin.port in (None, 5173, 8000):
        parser.error("Use a dedicated HTTP API bound to IPv4 loopback.")
    if args.output.exists():
        parser.error("Choose a new output file.")
    fixture = json.loads(args.credentials.read_text(encoding="utf-8"))["administrator"]
    credentials = {key: fixture[key] for key in ("username", "password")}
    until = date.today()
    since = until - timedelta(days=30)
    routes = (
        ("dashboard", "/api/dashboard"),
        ("medicine_search", "/api/medicines?q=demo&size=20"),
        ("inventory", "/api/inventory?size=20"),
        ("financials", f"/api/commerce/financials?start={since}&end={until}"),
        ("forecasts", "/api/intelligence/forecasts"),
        ("report_csv", f"/api/reports/monthly-sales?format=csv&start={since}&end={until}"),
    )
    stop = Event()
    token = [None]
    logins = []
    resources = []
    reason = "elapsed"

    with httpx.Client(base_url=origin, timeout=22, trust_env=False) as control:
        def login():
            started = perf_counter()
            result = control.post("/api/auth/login", json=credentials, headers={"Origin": str(origin)})
            logins.append((result.status_code, (perf_counter() - started) * 1000))
            result.raise_for_status()
            token[0] = control.cookies["piap_access"]

        for _ in range(3):
            login()
        for _, route in routes:
            control.get(route).raise_for_status()

        def worker(index):
            measurements = []
            with httpx.Client(base_url=origin, timeout=22, trust_env=False) as client:
                while not stop.is_set():
                    name, path = routes[index % len(routes)]
                    index += 1
                    begin = perf_counter()
                    try:
                        status = client.get(path, headers={"Authorization": f"Bearer {token[0]}"}).status_code
                    except httpx.RequestError:
                        status = 0
                    measurements.append((name, status, (perf_counter() - begin) * 1000))
                    stop.wait(.65)
            return measurements

        started = perf_counter()
        latest_login = started
        with ThreadPoolExecutor(max_workers=args.clients) as executor:
            tasks = [executor.submit(worker, index) for index in range(args.clients)]
            try:
                while perf_counter() - started < args.seconds:
                    available = free_memory()
                    if available is not None and available < 768 * 1024 * 1024:
                        reason = "memory_guard"
                        break
                    if perf_counter() - latest_login >= 180:
                        login()
                        latest_login = perf_counter()
                    try:
                        health = control.get("/api/operations/status", timeout=3)
                        health.raise_for_status()
                        counters = health.json()
                        resources.append({"seconds": perf_counter() - started, "free_host_bytes": available,
                                          "cpu_seconds": counters["cpu_seconds"],
                                          "resident_bytes": counters["resident_bytes"],
                                          "pool_checked_out": counters["database_pool"]["checked_out"]})
                    except httpx.HTTPError:
                        pass
                    remaining = max(0, args.seconds - (perf_counter() - started))
                    stop.wait(min(5, remaining))
            finally:
                stop.set()
            results = defaultdict(list)
            for task in tasks:
                for name, status, duration in task.result():
                    results[name].append((status, duration))

    elapsed = perf_counter() - started
    all_samples = [sample for samples in results.values() for sample in samples]
    evidence = {
        "clients": args.clients, "requested_seconds": args.seconds, "elapsed_seconds": round(elapsed, 2),
        "stop_reason": reason, "rps": round(len(all_samples) / elapsed, 2),
        "login": summary(logins), "total": summary(all_samples) if all_samples else None,
        "routes": {name: summary(samples) for name, samples in results.items()}, "resources": resources,
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(evidence, output, indent=2)
    print(json.dumps({key: value for key, value in evidence.items() if key != "resources"}))
    return 0 if all_samples else 1


if __name__ == "__main__":
    raise SystemExit(main())
