"""Measure a bounded, read-only mix against a loopback PIAP instance."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import ssl
from statistics import median
from time import perf_counter

import httpx

PATHS = (
    "/api/health",
    "/api/dashboard",
    "/api/commerce/financials",
    "/api/intelligence/forecasts",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("fixture", type=Path, help="Private browser fixture JSON containing an administrator")
    parser.add_argument("--ca", type=Path)
    parser.add_argument("--concurrency", type=int, choices=(1, 4, 8, 16), default=4)
    parser.add_argument("--rounds", type=int, choices=range(1, 31), default=6)
    args = parser.parse_args()
    url = httpx.URL(args.url)
    if url.host not in ("localhost", "127.0.0.1") or url.scheme not in ("http", "https"):
        parser.error("Use a loopback HTTP or HTTPS origin.")
    ca = ssl.create_default_context(cafile=str(args.ca)) if args.ca else True
    account = json.loads(args.fixture.read_text(encoding="utf-8"))["administrator"]
    with httpx.Client(base_url=url, verify=ca, trust_env=False, timeout=25.0) as control:
        response = control.post("/api/auth/login", headers={"Origin": str(url).rstrip("/")},
                                json={key: account[key] for key in ("username", "password")})
        response.raise_for_status()
        token = control.cookies["piap_access"]
        for path in PATHS:
            control.get(path).raise_for_status()

    def sample(worker):
        with httpx.Client(base_url=url, verify=ca, trust_env=False, headers={"Authorization": "Bearer " + token}, timeout=25.0) as client:
            stats = []
            for _ in range(args.rounds):
                for path in PATHS[worker % len(PATHS):] + PATHS[:worker % len(PATHS)]:
                    started = perf_counter()
                    try:
                        status = client.get(path).status_code
                    except httpx.RequestError:
                        status = 0
                    stats.append((path, status, (perf_counter() - started) * 1000))
            return stats

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        stats = [row for results in executor.map(sample, range(args.concurrency)) for row in results]
    wall = perf_counter() - started
    errors = 0
    for path in PATHS:
        times = sorted(timing for key, _, timing in stats if key == path)
        failed = sum(status != 200 for key, status, _ in stats if key == path)
        errors += failed
        print(f"{path}: n={len(times)} errors={failed} p50={median(times):.1f}ms "
              f"p95={times[math.ceil(len(times) * .95) - 1]:.1f}ms max={times[-1]:.1f}ms")
    print(f"{len(stats)} requests in {wall:.2f}s, {len(stats) / wall:.1f} req/s, {errors} errors")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
