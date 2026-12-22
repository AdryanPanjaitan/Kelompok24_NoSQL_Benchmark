"""Pengukuran tambahan: import 3x, read by key, latensi p95/p99, throughput, ukuran penyimpanan."""
import json, math, os, random, statistics, subprocess, tarfile, time
from datetime import datetime
from pathlib import Path
import requests

import import_dataset as imp
import benchmark_query_complex as bq

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results_v2" / "extra_results.json"
IMPORT_REPEATS = 3
KEYS = 1000          # jumlah kunci acak per pengulangan read by key
KEY_REPEATS = 5
QUERY_RUNS = 100     # eksekusi per skenario untuk p95/p99
CONTAINERS = {"ArangoDB": "kelompok24-arangodb", "SurrealDB": "kelompok24-surrealdb"}
result = {"created_at": datetime.now().astimezone().isoformat()}


def save():
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=4, ensure_ascii=False), encoding="utf-8")


def pct(values, p):
    s = sorted(values)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]


def stats_ms(seconds):
    ms = [v * 1000 for v in seconds]
    return {"n": len(ms), "mean_ms": statistics.mean(ms), "stdev_ms": statistics.stdev(ms),
            "p50_ms": pct(ms, 50), "p95_ms": pct(ms, 95), "p99_ms": pct(ms, 99),
            "throughput_ops_per_s": len(seconds) / sum(seconds)}


def clear(cfg):
    r = requests.put("http://127.0.0.1:8529/_db/benchmark_k24/_api/collection/records/truncate",
                     auth=("root", cfg["ARANGO_ROOT_PASSWORD"]), timeout=600)
    r.raise_for_status()
    bq.surreal_request("DELETE records RETURN NONE;")


def run_import(cfg):
    records = imp.load_dataset()
    times = {"ArangoDB": [], "SurrealDB": []}
    funcs = {"ArangoDB": (imp.import_arango, "ARANGO_ROOT_PASSWORD"),
             "SurrealDB": (imp.import_surreal, "SURREAL_ROOT_PASSWORD")}
    for rep in range(IMPORT_REPEATS):
        print(f"\n##### IMPORT {rep + 1}/{IMPORT_REPEATS}")
        clear(cfg)
        order = ["ArangoDB", "SurrealDB"] if rep % 2 == 0 else ["SurrealDB", "ArangoDB"]
        for db in order:
            f, key = funcs[db]
            times[db].append(f(records, cfg[key]))
    result["import"] = {db: {"runs_seconds": v, "mean_seconds": statistics.mean(v),
                             "stdev_seconds": statistics.stdev(v),
                             "records_per_s": len(records) / statistics.mean(v)}
                        for db, v in times.items()}
    save()
    return [r["record_id"] for r in records]


def get_one(db, key):
    if db == "ArangoDB":
        rows = bq.arango_request(f'RETURN DOCUMENT("records/{key}")')
    else:
        rows = bq.surreal_request(f"SELECT * FROM records:{key};")
    if not rows or not rows[0] or rows[0].get("record_id") != key:
        raise RuntimeError(f"Read by key {db} salah untuk {key}: {rows}")


def timed(f, *a):
    t = time.perf_counter()
    f(*a)
    return time.perf_counter() - t


def run_read_by_key(ids):
    rng = random.Random(24024)
    sets = [rng.sample(ids, KEYS) for _ in range(KEY_REPEATS)]
    times = {"ArangoDB": [], "SurrealDB": []}
    per_rep = {"ArangoDB": [], "SurrealDB": []}
    for db in times:
        for key in rng.sample(ids, 100):   # warm-up, tidak dihitung
            get_one(db, key)
    for rep, keys in enumerate(sets):
        order = ["ArangoDB", "SurrealDB"] if rep % 2 == 0 else ["SurrealDB", "ArangoDB"]
        for db in order:
            t = [timed(get_one, db, k) for k in keys]
            times[db] += t
            per_rep[db].append(statistics.mean(t) * 1000)
            print(f"Read by key {db} {rep + 1}/{KEY_REPEATS}: {per_rep[db][-1]:.3f} ms")
    result["read_by_key"] = {db: dict(stats_ms(v), mean_ms_per_repetition=per_rep[db],
                                      stdev_ms_between_repetitions=statistics.stdev(per_rep[db]))
                             for db, v in times.items()}
    save()


def run_queries():
    result["query_latency"] = {}
    for name, sc in bq.build_scenarios().items():
        result["query_latency"][name] = {}
        for db in ("ArangoDB", "SurrealDB"):
            bq.run_one(db, sc)
            t = [bq.run_one(db, sc)[0] for _ in range(QUERY_RUNS)]
            result["query_latency"][name][db] = stats_ms(t)
            s = result["query_latency"][name][db]
            print(f"{name} {db}: mean {s['mean_ms']:.2f} p95 {s['p95_ms']:.2f} p99 {s['p99_ms']:.2f} ms")
        save()


def inspect(container):
    out = subprocess.run(["docker", "inspect", container], capture_output=True, check=True).stdout
    d = json.loads(out)[0]
    args, hide = [], False
    for a in (d.get("Args") or []):
        low = a.lower()
        secret = hide or ("pass" in low and "=" in a)
        args.append("***" if secret else a)
        hide = low in ("--pass", "--password", "-p")
    # variabel environment sengaja tidak disimpan karena bisa berisi password
    return {"image": d["Config"]["Image"], "path": d.get("Path"), "args": args,
            "memory_limit_bytes": d["HostConfig"].get("Memory"),
            "mounts": [{"type": m.get("Type"), "destination": m.get("Destination")} for m in d.get("Mounts", [])]}


def dir_size(container, path):
    """Jumlah byte semua file di path. Memakai docker cp sehingga tidak perlu shell di container."""
    p = subprocess.Popen(["docker", "cp", f"{container}:{path}", "-"], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
        total = sum(m.size for m in tar if m.isfile())
    if p.wait() != 0:
        raise RuntimeError(f"docker cp gagal untuk {container}:{path}")
    return total


def surreal_path(info):
    for a in info["args"]:
        for prefix in ("rocksdb:", "surrealkv:", "file:", "surrealkv+versioned:"):
            if a.startswith(prefix):
                return "/" + a[len(prefix):].split("?")[0].lstrip("/")
    return None


def run_storage():
    result["environment"], result["storage"] = {}, {}
    for db, c in CONTAINERS.items():
        try:
            info = inspect(c)
            result["environment"][db] = info
            path = "/var/lib/arangodb3" if db == "ArangoDB" else surreal_path(info)
            if path is None:
                result["storage"][db] = {"note": "Tidak ditemukan penyimpanan disk pada argumen container (kemungkinan mode memory)."}
            else:
                result["storage"][db] = {"path": path, "bytes": dir_size(c, path)}
        except Exception as error:   # hasil lain tetap disimpan
            result["storage"][db] = {"error": str(error)}
        print(db, result["storage"][db])
    result["storage_note"] = ("Total file pada direktori data, termasuk berkas sistem, log/WAL, dan sisa data dari "
                              "pengujian sebelumnya; bukan ukuran murni 100.000 record.")
    save()


def main():
    cfg = imp.read_env()
    print("Data di 'records' pada kedua database akan DIHAPUS dan diimpor ulang 3 kali.")
    if input("Ketik HAPUS untuk lanjut: ") != "HAPUS":
        raise SystemExit("Dibatalkan.")
    ids = run_import(cfg)
    run_read_by_key(ids)
    run_queries()
    run_storage()
    print(f"\nSELESAI. Hasil: {OUT}")


if __name__ == "__main__":
    main()
