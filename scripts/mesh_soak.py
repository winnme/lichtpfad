"""Sample a single gateway with Digest authentication. Only write allowlisted metrics."""

import argparse
import getpass
import itertools
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from requests.auth import HTTPDigestAuth


def sample(get):
    status = get("/steinel/status")
    health = get("/api/health")
    result = {
        key: health[key]
        for key in (
            "uptimeMs",
            "heap",
            "heapFreeMin",
            "largest",
            "fragmentationPct",
            "loopStackFreeMin",
            "httpStackFreeMin",
            "allocationFailures",
            "queue",
            "capacity",
            "timeouts",
            "resetReason",
        )
    }
    result["version"] = status["gateway_version"]
    result["ready"] = status["mesh_ready"]
    result["pending"] = status["firmware_pending_validation"]
    result["tx"] = status["mesh_tx_attempts"]
    result["rx"] = status["mesh_rx_messages"]
    result["nodes"] = []
    for node in get("/api/nodes")["nodes"]:
        if not node["selected"]:
            continue
        row = {key: node[key] for key in ("address", "available", "pending_controls")}
        for field in ("threshold", "run_time"):
            seen = node[field + "_seen_ms"]
            row[field + "_age_ms"] = (
                (node["uptime_ms"] - seen) & 0xFFFFFFFF if seen else None
            )
        stats = node.get("read_health", {})
        for key in ("counts", "rssi", "samples", "p50_ms", "p95_ms", "max_ms"):
            if key in stats:
                row[key] = stats[key]
        result["nodes"].append(row)
    return result


READS = (
    "composition",
    "onoff",
    "lightness",
    "mode",
    "threshold",
    "runtime",
    "sensor",
    "metadata",
)


def traffic(rows):
    elapsed = attempts = excluded = 0
    devices = {}
    for previous, current in itertools.pairwise(rows):
        dt = (current["uptimeMs"] - previous["uptimeMs"]) & 0xFFFFFFFF
        if (
            not 0 < dt <= 0x7FFFFFFF
            or current["version"] != previous["version"]
            or current["tx"] < previous["tx"]
        ):
            excluded += 1
            continue
        elapsed += dt
        attempts += current["tx"] - previous["tx"]
        before = {n["address"]: n for n in previous["nodes"]}
        for node in current["nodes"]:
            address = node["address"]
            old = before.get(address, {}).get("counts", [])
            new = node.get("counts", [])
            if len(old) != len(READS) or len(new) != len(READS):
                continue
            report = devices.setdefault(address, {"excluded": 0, "reads": {}})
            for name, (ok, fail), (a, b) in zip(READS, old, new, strict=True):
                # The firmware halves saturated pairs. Never infer counts across a drop.
                if a < ok or b < fail:
                    report["excluded"] += 1
                    continue
                if a == ok and b == fail:
                    continue
                count = report["reads"].setdefault(name, {"ok": 0, "failed": 0})
                count["ok"] += a - ok
                count["failed"] += b - fail
    return {
        "tx_per_minute": round(attempts * 60000 / elapsed, 2) if elapsed else None,
        "excluded_intervals": excluded,
        "devices": devices,
    }


def longest_tx_without_rx(rows):
    """Count only adjacent observations with traffic in the same boot."""
    longest = current = 0
    for before, after in itertools.pairwise(rows):
        if "uptimeMs" not in before or "uptimeMs" not in after:
            current = 0
            continue
        dt = (after["uptimeMs"] - before["uptimeMs"]) & 0xFFFFFFFF
        if (
            0 < dt <= 0x7FFFFFFF
            and before["version"] == after["version"]
            and before["tx"] < after["tx"]
            and before.get("rx") is not None
            and before["rx"] == after.get("rx")
        ):
            current += dt
            longest = max(longest, current)
        else:
            current = 0
    return longest


def summarize(rows):
    good = [row for row in rows if "uptimeMs" in row]
    if not good:
        return {"samples": len(rows), "errors": len(rows)}
    # Unsigned counter rollover is normal after ~49.7 days.
    resets = sum(
        ((b["uptimeMs"] - a["uptimeMs"]) & 0xFFFFFFFF) > 0x7FFFFFFF
        for a, b in itertools.pairwise(good)
    )
    return {
        "samples": len(rows),
        "errors": len(rows) - len(good),
        "restarts": resets,
        "longest_tx_without_rx_ms": longest_tx_without_rx(rows),
        "max_gap_s": max(
            (b["time"] - a["time"] for a, b in itertools.pairwise(good)), default=None
        ),
        "pending_validation_samples": sum(r["pending"] for r in good),
        **traffic(good),
        "duration_s": good[-1]["time"] - good[0]["time"],
        "versions": sorted({r["version"] for r in good}),
        "heap_min": min(r["heapFreeMin"] for r in good),
        "http_stack_min": min(r["httpStackFreeMin"] for r in good),
        "allocation_failures_max": max(r["allocationFailures"] for r in good),
        "mesh_unready": sum(not r["ready"] for r in good),
        "offline_samples": sum(
            any(not n["available"] for n in r["nodes"]) for r in good
        ),
        "heap_delta": good[-1]["heap"] - good[0]["heap"],
    }


def monitor(base, password, path, hours=72, interval=60):
    url = urlsplit(base)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("Expected a gateway origin")
    if not (0 < hours <= 720 and 15 <= interval <= 3600):
        raise ValueError("Check duration and interval")
    with requests.Session() as session:
        session.trust_env = False
        session.auth = HTTPDigestAuth("admin", password)

        def get(route):
            response = session.get(
                base.rstrip("/") + route, timeout=8, allow_redirects=False
            )
            if response.status_code in (401, 403):
                raise PermissionError("Gateway rejected login")
            if response.status_code != 200:
                raise ValueError("Unexpected gateway response")
            return response.json()

        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as stream:
            end = time.monotonic() + 3600 * hours
            while True:
                started = time.monotonic()
                try:
                    row = sample(get)
                except (
                    requests.RequestException,
                    ValueError,
                    KeyError,
                    TypeError,
                ) as error:
                    row = {"error": type(error).__name__}
                row["time"] = int(time.time())
                print(json.dumps(row, separators=(",", ":")), file=stream, flush=True)
                if started >= end:
                    break
                time.sleep(max(0, min(end, started + interval) - time.monotonic()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--gateway", help="Record a new file. Omit to summarize an existing file."
    )
    parser.add_argument("--hours", type=float, default=72)
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    if args.gateway:
        monitor(args.gateway, getpass.getpass(), args.file, args.hours, args.interval)
    print(
        json.dumps(
            summarize(
                [json.loads(line) for line in args.file.read_text().splitlines()]
            ),
            indent=2,
        )
    )
