"""Concurrent submission load test against Circuit (Stream A).

usage: uv run --with httpx loadtest.py --tokens tokens.json --concurrency 5 --text sample_analysis.txt --label run1

tokens.json: {"users": [{"email": ..., "access_token": ...}, ...]}
Submissions are round-robined across users so no single user exhausts its daily cap.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time

import httpx

BASE = "https://beta.getcircuit.app"


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = min(len(s) - 1, int(round((p / 100) * (len(s) - 1))))
    return s[k]


async def one_submission(idx: int, token: str, text: str, t0: float, results: list):
    rec = {"idx": idx, "events": [], "status": None, "error": None, "start": None, "end": None,
           "unavailable": None, "verdict": None, "finding_count": None, "http_status": None}
    results.append(rec)
    rec["start"] = time.monotonic() - t0
    try:
        async with httpx.AsyncClient(base_url=BASE, timeout=httpx.Timeout(30.0, read=400.0)) as client:
            async with client.stream(
                "POST", "/api/submissions",
                data={"text": text},
                headers={"Authorization": f"Bearer {token}"},
            ) as resp:
                rec["http_status"] = resp.status_code
                if resp.status_code != 200:
                    body = await resp.aread()
                    rec["status"] = "http_error"
                    rec["error"] = body.decode(errors="replace")[:300]
                    return
                event = None
                async for line in resp.aiter_lines():
                    now = time.monotonic() - t0
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        try:
                            data = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            data = {"raw": line[:200]}
                        if event == "progress":
                            rec["events"].append((round(now, 1), f"step{data.get('step')}:{data.get('category') or 'context'}={data.get('status')}"))
                        elif event == "report":
                            rec["status"] = "report"
                            rec["verdict"] = data.get("verdict")
                            rec["finding_count"] = data.get("finding_count")
                            rec["unavailable"] = [u.get("category") + ":" + u.get("reason") for u in data.get("unavailable_categories", [])]
                            rec["events"].append((round(now, 1), "report"))
                        elif event == "error":
                            rec["status"] = "error"
                            rec["error"] = f"{data.get('code')}: {str(data.get('message'))[:200]}"
                            rec["events"].append((round(now, 1), f"error:{data.get('code')}"))
                        else:
                            rec["events"].append((round(now, 1), f"{event}"))
                        event = None
    except Exception as exc:  # noqa: BLE001
        rec["status"] = "exception"
        rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
    finally:
        rec["end"] = time.monotonic() - t0


async def health_poller(stop: asyncio.Event, samples: list, t0: float):
    async with httpx.AsyncClient(base_url=BASE, timeout=20.0) as client:
        while not stop.is_set():
            s = time.monotonic()
            try:
                r = await client.get("/health")
                samples.append((round(s - t0, 1), round((time.monotonic() - s) * 1000), r.status_code))
            except Exception as exc:  # noqa: BLE001
                samples.append((round(s - t0, 1), None, type(exc).__name__))
            try:
                await asyncio.wait_for(stop.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                pass


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokens", required=True)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--text", required=True)
    ap.add_argument("--label", default="run")
    args = ap.parse_args()

    users = json.load(open(args.tokens))["users"]
    text = open(args.text).read()
    t0 = time.monotonic()
    results: list = []
    samples: list = []
    stop = asyncio.Event()
    poller = asyncio.create_task(health_poller(stop, samples, t0))
    tasks = [
        asyncio.create_task(one_submission(i, users[i % len(users)]["access_token"], text, t0, results))
        for i in range(args.concurrency)
    ]
    await asyncio.gather(*tasks)
    stop.set()
    await poller

    print(f"=== {args.label}: {args.concurrency} concurrent submissions, wall {time.monotonic() - t0:.1f}s ===")
    for r in sorted(results, key=lambda r: r["idx"]):
        dur = (r["end"] or 0) - (r["start"] or 0)
        first = next((t for t, e in r["events"] if e.startswith("step1")), None)
        print(f"#{r['idx']:>2} {r['status']!s:9} http={r['http_status']} total={dur:6.1f}s ctx_done={first} verdict={r['verdict']} findings={r['finding_count']} unavailable={r['unavailable']} err={r['error']}")
        print("     ", " ".join(f"{t}s:{e}" for t, e in r["events"]))
    ok = [r for r in results if r["status"] == "report"]
    durs = [r["end"] - r["start"] for r in ok]
    if durs:
        print(f"reports: {len(ok)}/{len(results)}  p50={statistics.median(durs):.1f}s max={max(durs):.1f}s")
    unavailable_total = sum(len(r["unavailable"] or []) for r in ok)
    print(f"unavailable categories across reports: {unavailable_total} of {7 * len(ok)}")
    lat = [ms for _, ms, code in samples if ms is not None]
    bad = [s for s in samples if s[2] != 200]
    if lat:
        print(f"/health during run: n={len(lat)} p50={pct(lat,50)}ms p95={pct(lat,95)}ms max={max(lat)}ms non-200/errors={len(bad)}")
    json.dump({"results": results, "health": samples}, open(f"{args.label}.json", "w"), indent=1, default=str)


asyncio.run(main())
