"""Burst of authenticated GET /api/rate-limit calls (Supabase auth roundtrip + 2 DB writes each).
Models N users opening the app at once. usage: uv run --with httpx apitest.py --tokens tokens.json --n 200 --concurrency 100"""
import argparse, asyncio, json, time, statistics
import httpx

BASE = "https://beta.getcircuit.app"

async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tokens", required=True); ap.add_argument("--n", type=int, default=200); ap.add_argument("--concurrency", type=int, default=100)
    a = ap.parse_args()
    users = json.load(open(a.tokens))["users"]
    sem = asyncio.Semaphore(a.concurrency)
    lat, codes, errs = [], {}, []
    async with httpx.AsyncClient(base_url=BASE, timeout=60.0, limits=httpx.Limits(max_connections=a.concurrency)) as client:
        async def one(i):
            async with sem:
                s = time.monotonic()
                try:
                    r = await client.get("/api/rate-limit", headers={"Authorization": f"Bearer {users[i % len(users)]['access_token']}"})
                    codes[r.status_code] = codes.get(r.status_code, 0) + 1
                    if r.status_code != 200: errs.append(r.text[:120])
                except Exception as e:
                    codes["exc"] = codes.get("exc", 0) + 1; errs.append(f"{type(e).__name__}: {e}"[:120])
                lat.append((time.monotonic() - s) * 1000)
        t0 = time.monotonic()
        await asyncio.gather(*(one(i) for i in range(a.n)))
        wall = time.monotonic() - t0
    s = sorted(lat)
    print(f"n={a.n} conc={a.concurrency} wall={wall:.1f}s rps={a.n/wall:.1f} codes={codes} p50={statistics.median(s):.0f}ms p95={s[int(0.95*(len(s)-1))]:.0f}ms max={s[-1]:.0f}ms")
    for e in sorted(set(errs))[:5]: print("  err:", e)

asyncio.run(main())
