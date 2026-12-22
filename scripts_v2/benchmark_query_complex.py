import os
import json
import time
import statistics
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

# ============================================================
# BENCHMARK QUERY KOMPLEKS - KELOMPOK 24
# Dataset: 100.000 record | Pengulangan: 5 kali
# Database: ArangoDB dan SurrealDB
# ============================================================

SCRIPT_DIR = Path(__file__).resolve().parent

# Jika script berada di folder "scripts", file .env dan results berada
# satu tingkat di atasnya (folder utama project).
if (SCRIPT_DIR / ".env").exists():
    ROOT = SCRIPT_DIR
elif (SCRIPT_DIR.parent / ".env").exists():
    ROOT = SCRIPT_DIR.parent
else:
    # Default struktur project: project/scripts/benchmark_query_complex.py
    ROOT = SCRIPT_DIR.parent

ENV_FILE = ROOT / ".env"
RESULTS_DIR = ROOT / "results_v2"
RESULTS_DIR.mkdir(exist_ok=True)
OUTPUT_FILE = RESULTS_DIR / "query_results.json"

load_dotenv(ENV_FILE)

TARGET_RECORDS = 100_000
REPEATS = 5
TIMEOUT = 300

# Sesuai konfigurasi project pada tahap sebelumnya.
ARANGO_URL = os.getenv("ARANGO_URL", "http://127.0.0.1:8529").replace("localhost", "127.0.0.1")
ARANGO_USER = os.getenv("ARANGO_ROOT_USER", "root")
ARANGO_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD")
ARANGO_DATABASE = os.getenv("ARANGO_DATABASE", "benchmark_k24")
ARANGO_COLLECTION = os.getenv("ARANGO_COLLECTION", "records")

SURREAL_URL = os.getenv("SURREAL_URL", "http://127.0.0.1:8000").replace("localhost", "127.0.0.1")
SURREAL_USER = os.getenv("SURREAL_ROOT_USER", "root")
SURREAL_PASSWORD = os.getenv("SURREAL_ROOT_PASSWORD")
SURREAL_NAMESPACE = os.getenv("SURREAL_NS", "main")
SURREAL_DATABASE = os.getenv("SURREAL_DB", "benchmark_k24")
SURREAL_TABLE = os.getenv("SURREAL_TABLE", "records")

DEPARTMENT = "Teknik Komputer"
MIN_AGE = 25
MAX_AGE = 40
TOP_N = 100
SESSION = requests.Session()


def require_configuration():
    missing = []
    if not ARANGO_PASSWORD:
        missing.append("ARANGO_ROOT_PASSWORD")
    if not SURREAL_PASSWORD:
        missing.append("SURREAL_ROOT_PASSWORD")

    if missing:
        raise RuntimeError(
            "Variabel berikut belum ditemukan: "
            + ", ".join(missing)
            + f"\\nLokasi .env yang diperiksa: {ENV_FILE}"
            + "\\nPastikan nama variabel di .env persis sama dan script "
              "dijalankan dari struktur folder project yang benar."
        )


def arango_request(query):
    url = f"{ARANGO_URL}/_db/{ARANGO_DATABASE}/_api/cursor"
    response = SESSION.post(
        url,
        auth=(ARANGO_USER, ARANGO_PASSWORD),
        json={"query": query, "batchSize": 1000},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()

    if payload.get("error"):
        raise RuntimeError(f"ArangoDB: {payload}")

    return payload.get("result", [])


def surreal_request(query):
    url = f"{SURREAL_URL}/sql"
    headers = {
        "Accept": "application/json",
        "Content-Type": "text/plain",
        "surreal-ns": SURREAL_NAMESPACE,
        "surreal-db": SURREAL_DATABASE,
    }

    response = SESSION.post(
        url,
        auth=(SURREAL_USER, SURREAL_PASSWORD),
        headers=headers,
        data=query.encode("utf-8"),
        timeout=TIMEOUT,
    )
    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError(
            "SurrealDB tidak mengembalikan JSON: " + response.text[:500]
        )

    # Endpoint /sql biasanya mengembalikan daftar hasil per statement.
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                if item.get("status") == "ERR" or item.get("error"):
                    raise RuntimeError(f"SurrealDB: {item}")
        if not payload:
            return []
        last = payload[-1]
        if isinstance(last, dict):
            return last.get("result", [])
    if isinstance(payload, dict):
        if payload.get("error"):
            raise RuntimeError(f"SurrealDB: {payload}")
        return payload.get("result", [])

    return payload


def build_scenarios():
    # Query dibuat setara secara logika untuk kedua database.
    # Semua skenario mengembalikan hasil yang dibatasi/agregat agar
    # waktu transfer data tidak mendominasi pengukuran.
    return {
        "filter_department": {
            "description": f"Hitung record departemen {DEPARTMENT}",
            "arango": f"""
                FOR doc IN {ARANGO_COLLECTION}
                    FILTER doc.department == 'Teknik Komputer'
                    COLLECT WITH COUNT INTO total
                    RETURN {{ total: total }}
            """,
            "surreal": (
                f"SELECT count() AS total FROM {SURREAL_TABLE} "
                f"WHERE department = '{DEPARTMENT}' GROUP ALL;"
            ),
        },
        "filter_age_range": {
            "description": f"Hitung record usia {MIN_AGE}-{MAX_AGE} tahun",
            "arango": f"""
                FOR doc IN {ARANGO_COLLECTION}
                    FILTER doc.age >= 25 AND doc.age <= 40
                    COLLECT WITH COUNT INTO total
                    RETURN {{ total: total }}
            """,
            "surreal": (
                f"SELECT count() AS total FROM {SURREAL_TABLE} "
                f"WHERE age >= {MIN_AGE} AND age <= {MAX_AGE} GROUP ALL;"
            ),
        },
        "sort_score_top_100": {
            "description": f"Urutkan skor tertinggi dan ambil {TOP_N} record",
            "arango": f"""
                FOR doc IN {ARANGO_COLLECTION}
                    SORT doc.score DESC
                    LIMIT {TOP_N}
                    RETURN {{ record_id: doc.record_id, score: doc.score }}
            """,
            "surreal": (
                f"SELECT record_id, score FROM {SURREAL_TABLE} "
                f"ORDER BY score DESC LIMIT {TOP_N};"
            ),
        },
        "multiple_conditions": {
            "description": "Hitung record dengan departemen, usia, dan status aktif",
            "arango": f"""
                FOR doc IN {ARANGO_COLLECTION}
                    FILTER doc.department == 'Teknik Komputer'
                    FILTER doc.age >= 25 AND doc.age <= 40
                    FILTER doc.is_active == true
                    COLLECT WITH COUNT INTO total
                    RETURN {{ total: total }}
            """,
            "surreal": (
                f"SELECT count() AS total FROM {SURREAL_TABLE} "
                f"WHERE department = '{DEPARTMENT}' "
                f"AND age >= {MIN_AGE} AND age <= {MAX_AGE} "
                f"AND is_active = true GROUP ALL;"
            ),
        },
        "aggregation_by_department": {
            "description": "Agregasi jumlah record dan rata-rata skor per departemen",
            "arango": f"""
                FOR doc IN {ARANGO_COLLECTION}
                    COLLECT department = doc.department
                    AGGREGATE total = COUNT(), avg_score = AVERAGE(doc.score)
                    SORT department
                    RETURN {{
                        department: department,
                        total: total,
                        avg_score: avg_score
                    }}
            """,
            "surreal": (
                f"SELECT department, count() AS total, "
                f"math::mean(score) AS avg_score "
                f"FROM {SURREAL_TABLE} GROUP BY department;"
            ),
        },
    }


def run_one(database, scenario):
    start = time.perf_counter()

    if database == "ArangoDB":
        result = arango_request(scenario["arango"])
    else:
        result = surreal_request(scenario["surreal"])

    elapsed = time.perf_counter() - start
    return elapsed, result


def summarize(values):
    return {
        "runs_seconds": [round(value, 6) for value in values],
        "mean_seconds": round(statistics.mean(values), 6),
        "median_seconds": round(statistics.median(values), 6),
        "min_seconds": round(min(values), 6),
        "max_seconds": round(max(values), 6),
        "stdev_seconds": round(statistics.stdev(values), 6)
        if len(values) > 1 else 0.0,
    }



def extract_count(payload):
    """Ambil angka total dari format respons ArangoDB/SurrealDB."""
    if isinstance(payload, bool):
        return None
    if isinstance(payload, (int, float)):
        return int(payload)
    if isinstance(payload, list):
        for item in payload:
            value = extract_count(item)
            if value is not None:
                return value
    if isinstance(payload, dict):
        for key in ("total", "count", "result"):
            if key in payload:
                value = extract_count(payload[key])
                if value is not None:
                    return value
    return None


def main():
    require_configuration()

    print("=" * 66)
    print("BENCHMARK QUERY KOMPLEKS - KELOMPOK 24")
    print("=" * 66)
    print(f"Target dataset : {TARGET_RECORDS:,} record")
    print(f"Pengulangan    : {REPEATS} kali per skenario")
    print("Database       : ArangoDB dan SurrealDB")
    print("")

    scenarios = build_scenarios()
    results = {
        "project": "Kelompok24_NoSQL_Benchmark",
        "benchmark": "complex_queries",
        "dataset": "records_100k",
        "target_records": TARGET_RECORDS,
        "repeats": REPEATS,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "notes": (
            "Waktu diukur pada sisi client menggunakan perf_counter; "
            "termasuk waktu request, eksekusi server, dan transfer respons."
        ),
        "scenarios": {},
    }

    print("Memeriksa koneksi dan jumlah data...")
    # Pemeriksaan jumlah record dilakukan di luar pengukuran benchmark.
    arango_count = arango_request(
        f"RETURN LENGTH(FOR doc IN {ARANGO_COLLECTION} RETURN 1)"
    )
    surreal_count = surreal_request(
        f"SELECT count() AS total FROM {SURREAL_TABLE} GROUP ALL;"
    )

    arango_total = extract_count(arango_count)
    surreal_total = extract_count(surreal_count)

    print(f"Jumlah ArangoDB : {arango_total}")
    print(f"Jumlah SurrealDB: {surreal_total}")

    if arango_total != TARGET_RECORDS or surreal_total != TARGET_RECORDS:
        raise RuntimeError(
            "Jumlah record tidak sesuai target 100.000. "
            "Benchmark dihentikan agar hasil tidak menyesatkan."
        )

    print("Validasi jumlah record: LULUS (100.000 pada kedua database).")
    print("")

    # Warm-up satu kali per query dan database, tidak dimasukkan ke hasil.
    print("Menjalankan warm-up (tidak dihitung)...")
    for name, scenario in scenarios.items():
        for database in ("ArangoDB", "SurrealDB"):
            run_one(database, scenario)
        print(f"Warm-up selesai: {name}")

    print("")
    print("Memulai pengukuran...")
    for name, scenario in scenarios.items():
        print("")
        print("-" * 66)
        print(f"SKENARIO: {name}")
        print(scenario["description"])
        results["scenarios"][name] = {
            "description": scenario["description"],
            "ArangoDB": {},
            "SurrealDB": {},
        }

        for database in ("ArangoDB", "SurrealDB"):
            print(f"\n{database}")
            timings = []
            for run_number in range(1, REPEATS + 1):
                elapsed, _ = run_one(database, scenario)
                timings.append(elapsed)
                print(
                    f"Pengulangan {run_number}/{REPEATS}: "
                    f"{elapsed:.6f} detik"
                )

            results["scenarios"][name][database] = summarize(timings)
            print(
                f"Rata-rata {database}: "
                f"{statistics.mean(timings):.6f} detik"
            )

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print("")
    print("=" * 66)
    print("BENCHMARK QUERY KOMPLEKS SELESAI")
    print("=" * 66)
    print(f"Hasil disimpan: {OUTPUT_FILE}")
    print("")
    print("RINGKASAN RATA-RATA")
    for name, scenario_result in results["scenarios"].items():
        print(f"\n{name}")
        for database in ("ArangoDB", "SurrealDB"):
            avg = scenario_result[database]["mean_seconds"]
            print(f"  {database}: {avg:.6f} detik")


if __name__ == "__main__":
    try:
        main()
    except requests.exceptions.RequestException as exc:
        print("\nBENCHMARK GAGAL: masalah koneksi HTTP.")
        print(str(exc))
        print("Periksa status container, URL, kredensial, dan database.")
        raise SystemExit(1)
    except Exception as exc:
        print("\nBENCHMARK GAGAL.")
        print(f"{type(exc).__name__}: {exc}")
        raise SystemExit(1)
