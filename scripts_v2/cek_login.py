"""Membandingkan latensi SurrealDB: login password di tiap request vs token.
Hanya membaca data (tidak menghapus / mengubah apa pun)."""
import json, random, statistics, time
from datetime import datetime
from pathlib import Path

import requests
import benchmark_query_complex as bq

OUT = Path(__file__).resolve().parent.parent / "results_v2" / "auth_results.json"
KEYS, REPEATS, QUERY_RUNS = 1000, 5, 100


def signin():
    r = requests.post(f"{bq.SURREAL_URL}/signin", headers={"Accept": "application/json"},
                      json={"user": bq.SURREAL_USER, "pass": bq.SURREAL_PASSWORD}, timeout=60)
    r.raise_for_status()
    return r.json()["token"]


def make(token):
    session = requests.Session()
    headers = {"Accept": "application/json", "Content-Type": "text/plain",
               "surreal-ns": bq.SURREAL_NAMESPACE, "surreal-db": bq.SURREAL_DATABASE}
    auth = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        auth = (bq.SURREAL_USER, bq.SURREAL_PASSWORD)

    def run(query):
        start = time.perf_counter()
        r = session.post(f"{bq.SURREAL_URL}/sql", headers=headers, auth=auth,
                         data=query.encode("utf-8"), timeout=600)
        r.raise_for_status()
        payload = r.json()
        elapsed = time.perf_counter() - start
        last = payload[-1]
        if last.get("status") == "ERR":
            raise RuntimeError(last)
        return elapsed, last.get("result")
    return run


def stats(seconds):
    v = sorted(x * 1000 for x in seconds)
    pct = lambda p: v[min(len(v) - 1, max(0, int(-(-p * len(v) // 100)) - 1))]
    return {"n": len(v), "mean_ms": statistics.mean(v), "stdev_ms": statistics.stdev(v),
            "p50_ms": pct(50), "p95_ms": pct(95), "p99_ms": pct(99),
            "throughput_ops_per_s": 1000 / statistics.mean(v)}


def main():
    bq.require_configuration()
    modes = {"password": make(None), "token": make(signin())}
    rows = modes["token"]("SELECT VALUE record_id FROM records;")[1]
    if len(rows) != 100000:
        raise RuntimeError(f"Data SurrealDB {len(rows)} record, harusnya 100000")
    ids = sorted(rows)
    result = {"created_at": datetime.now().astimezone().isoformat(), "read_by_key": {}, "query_latency": {}}

    rng = random.Random(24024)
    sets = [rng.sample(ids, KEYS) for _ in range(REPEATS)]
    times = {m: [] for m in modes}
    for run in modes.values():
        for k in rng.sample(ids, 100):  # warm-up
            run(f"SELECT * FROM records:{k};")
    for rep, keys in enumerate(sets):
        order = list(modes) if rep % 2 == 0 else list(modes)[::-1]
        for m in order:
            t = []
            for k in keys:
                elapsed, res = modes[m](f"SELECT * FROM records:{k};")
                if not res or res[0].get("record_id") != k:
                    raise RuntimeError(f"Read by key salah: {k} {res}")
                t.append(elapsed)
            times[m] += t
            print(f"Read by key [{m}] {rep + 1}/{REPEATS}: {statistics.mean(t) * 1000:.2f} ms")
    result["read_by_key"] = {m: stats(t) for m, t in times.items()}

    for name, sc in bq.build_scenarios().items():
        query = sc["surreal"]
        result["query_latency"][name] = {}
        for m, run in modes.items():
            run(query)
            s = stats([run(query)[0] for _ in range(QUERY_RUNS)])
            result["query_latency"][name][m] = s
            print(f"{name} [{m}]: {s['mean_ms']:.2f} ms")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=4), encoding="utf-8")
    print(f"\nTersimpan: {OUT}")


if __name__ == "__main__":
    main()
