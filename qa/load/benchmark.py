"""Measure only a local or explicitly authorized PulseNews Yandex staging backend."""

import argparse
import asyncio
import json
import math
import secrets
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx

MIX = ("feed", "feed", "user", "feed", "ai", "feed", "feed", "login", "feed", "user",
       "feed", "ai", "feed", "feed", "user", "feed", "ai", "feed", "user", "feed")
ML_SAMPLE = {"title": "Local benchmark news", "content": "Synthetic text. No external providers are used."}


def distribution(samples):
    values = sorted(samples)
    return {f"p{q}_ms": round(values[math.ceil(len(values) * q / 100) - 1], 2) if values else None
            for q in (50, 95, 99)}


def require(response, status):
    if response.status_code != status:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: expected {status}, got {response.status_code}")
    return response.json()


async def setup_user(client, auth_header):
    credentials = {"email": f"pulse-load-{secrets.token_hex(8)}@example.invalid", "password": secrets.token_urlsafe(24) + "A1!"}
    result = require(await client.post("/api/auth/register", json={**credentials, "consent": True}), 201)
    return credentials, {auth_header: f"Bearer {result['access_token']}"}


async def check_rate_limit(client, peer, auth_header):
    credentials, headers = await setup_user(client, auth_header)
    login = require(await peer.post("/api/auth/login", json=credentials), 200)
    second_session = {auth_header: f"Bearer {login['access_token']}"}
    # A second session cannot obtain a fresh budget for the same account.
    for endpoint, auth in ((client, headers), (peer, second_session)):
        for _ in range(30):
            require(await endpoint.get("/api/auth/me", headers=auth), 200)
    rejected = await peer.get("/api/users/preferences", headers=second_session)
    require(rejected, 429)
    retry_after = int(rejected.headers.get("Retry-After", "0"))
    if not 1 <= retry_after <= 60:
        raise RuntimeError("Missing or invalid Retry-After for the user quota")
    return {"accepted": 60, "rejected": 1, "status": 429, "retry_after_seconds": retry_after,
            "two_sessions": True, "two_targets": client is not peer}


async def phase(client, users, rate, duration):
    routes = {"feed": ("GET", "/api/news"), "user": ("GET", "/api/users/preferences"),
              "ai": ("POST", "/api/ml/summary"), "login": ("POST", "/api/auth/login")}
    observations = {route: [] for route in routes}
    pending = set()
    dropped = 0
    start = perf_counter()

    async def send(route, user, queued_at):
        payload, headers = user
        method, path = routes[route]
        kwargs = {"headers": headers} if route == "user" else {}
        if route in ("login", "ai"):
            kwargs["json"] = payload if route == "login" else ML_SAMPLE
        try:
            response = await client.request(method, path, **kwargs)
            status, cache = response.status_code, response.headers.get("X-Feed-Cache")
        except httpx.RequestError:
            status, cache = 0, None
        observations[route].append((status, (perf_counter() - queued_at) * 1_000, cache))

    # Open-loop schedule: latency includes time spent waiting in the generator, and drops fail the run.
    for i in range(rate * duration):
        queued_at = start + i / rate
        await asyncio.sleep(max(0, queued_at - perf_counter()))
        pending = {task for task in pending if not task.done()}
        if len(pending) >= 32:
            dropped += 1
            continue
        route = MIX[i % len(MIX)]
        user = users[(i // len(MIX) + i) % len(users)]
        pending.add(asyncio.create_task(send(route, user, queued_at)))
    await asyncio.gather(*pending)
    await asyncio.sleep(max(0, start + duration - perf_counter()))
    seconds = perf_counter() - start
    requests = sum(len(samples) for samples in observations.values())
    stats = {route: {
        **distribution([ms for _, ms, _ in samples]),
        "status_counts": dict(Counter(str(code) for code, _, _ in samples)),
    } for route, samples in observations.items()}
    hits = [ms for code, ms, cache in observations["feed"] if code == 200 and cache == "HIT"]
    return {
        "target_rps": rate, "rps": round(requests / seconds, 2), "requests": requests, "dropped": dropped,
        "errors": sum(code != 200 for samples in observations.values() for code, _, _ in samples),
        "feed_cache_hits": len(hits), "feed_cached": distribution(hits), "routes": stats,
    }


def docker(args):
    return subprocess.run(["docker", *args], check=True, text=True, capture_output=True, timeout=20).stdout


async def sample_resources(containers, samples, stop, start):
    while not stop.is_set():
        line_output = await asyncio.to_thread(docker, ["stats", "--no-stream", "--format", "{{json .}}", *containers])
        for line in line_output.splitlines():
            row = json.loads(line)
            samples.append({"seconds": round(perf_counter() - start, 2), "name": row["Name"],
                            "cpu": row["CPUPerc"], "memory": row["MemUsage"]})
        try:
            await asyncio.wait_for(stop.wait(), 8)
        except TimeoutError:
            pass


async def run(args):
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "phases": {}, "resources": []}
    async with httpx.AsyncClient(base_url=args.url, timeout=5, trust_env=False,
                                 limits=httpx.Limits(max_connections=32, max_keepalive_connections=32)) as client:
        health = require(await client.get("/api/health"), 200)
        if health.get("db") != "up" or not health.get("news"):
            raise RuntimeError("Benchmark requires an isolated healthy backend with test news")
        first_feed = require(await client.get("/api/news"), 200)
        # The cloud load balancer can send consecutive requests to different instances.
        for _ in range(12):
            if (await client.get("/api/news")).headers.get("X-Feed-Cache") == "HIT":
                break
        else:
            raise RuntimeError("Enable the anonymous feed cache on the test target before benchmarking")
        users = [await setup_user(client, args.auth_header) for _ in range(24)]
        if args.quota_peer:
            async with httpx.AsyncClient(base_url=args.quota_peer, timeout=5, trust_env=False) as peer:
                report["rate_limit"] = await check_rate_limit(client, peer, args.auth_header)
        else:
            report["rate_limit"] = await check_rate_limit(client, client, args.auth_header)
        article = first_feed["items"][0]["id"]
        require(await client.post(f"/api/news/{article}/summary", headers=users[0][1]), 200)

        stop = asyncio.Event()
        start = perf_counter()
        resource_task = (asyncio.create_task(sample_resources(args.docker_container, report["resources"], stop, start))
                         if args.docker_container else None)
        try:
            for name, rate, secs in (("steady", args.rps, args.steady), ("peak", args.peak_rps, args.peak),
                                     ("recovery", args.rps, args.recovery)):
                offset = round(perf_counter() - start, 2)
                data = await phase(client, users, rate, secs)
                data.update(start_seconds=offset, end_seconds=round(perf_counter() - start, 2))
                report["phases"][name] = data
                print(name, json.dumps({key: value for key, value in data.items() if key != "routes"}), flush=True)
        finally:
            stop.set()
            if resource_task:
                await resource_task
        require(await client.get("/api/health"), 200)
    if args.docker_container:
        report["container_restarts"] = {
            name: int(docker(["inspect", "--format", "{{.RestartCount}}", name]).strip())
            for name in args.docker_container
        }
    return report


def valid_target(value, allow_staging=False):
    url = urlsplit(value)
    is_local = url.hostname in {"localhost", "127.0.0.1", "::1"} and url.scheme in {"http", "https"}
    is_staging = (allow_staging and url.scheme == "https" and (url.hostname or "").endswith(
        (".containers.yandexcloud.net", ".containers.cloud.yandex.net")))
    return ((is_local or is_staging) and url.path in {"", "/"} and url.username is None
            and not url.query and not url.fragment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--allow-staging", action="store_true", help="Confirm this is your own provisioned Yandex staging")
    parser.add_argument("--auth-header", choices=("Authorization", "X-PulseNews-Authorization"), default="Authorization")
    parser.add_argument("--quota-peer", help="A second local replica sharing the same database, for the quota check")
    parser.add_argument("--rps", type=int, default=20)
    parser.add_argument("--peak-rps", type=int, default=60)
    parser.add_argument("--steady", type=int, default=45)
    parser.add_argument("--peak", type=int, default=20)
    parser.add_argument("--recovery", type=int, default=45)
    parser.add_argument("--docker-container", action="append", default=[])
    parser.add_argument("--output", type=Path, default=Path("load-results.json"))
    args = parser.parse_args()
    if not valid_target(args.url, args.allow_staging):
        parser.error("Use localhost or an authorized staging invocation URL without a path or credentials")
    if args.quota_peer and not (valid_target(args.url) and valid_target(args.quota_peer)):
        parser.error("The quota peer may only be used with two local replicas")
    if not 1 <= args.rps <= args.peak_rps <= 100:
        parser.error("Require 1 <= --rps <= --peak-rps <= 100")
    lengths = (args.steady, args.peak, args.recovery)
    if min(lengths) < 2 or sum(lengths) > 600:
        parser.error("Use stages of at least 2s, totaling at most 600s")
    report = asyncio.run(run(args))
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(any(phase["errors"] or phase["dropped"] or phase["rps"] < phase["target_rps"] * 0.98
                   or phase["feed_cached"]["p95_ms"] is None or phase["feed_cached"]["p95_ms"] > 500
                   for phase in report["phases"].values()) or any(report.get("container_restarts", {}).values()))


if __name__ == "__main__":
    raise SystemExit(main())
