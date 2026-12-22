
"""
BENCHMARK CRUD KELOMPOK 24
Perbandingan ArangoDB dan SurrealDB

Dataset     : 100.000 record
Batch       : 1.000 record
Pengulangan : 5 kali
Operasi     : CREATE, READ, UPDATE, DELETE
"""

import os
import json
import time
import base64
import statistics
from pathlib import Path

import requests
from dotenv import load_dotenv


# =====================================================
# 1. KONFIGURASI
# =====================================================

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent

DATASET_FILE = ROOT / "dataset" / "records_100k.jsonl"
RESULT_DIR = ROOT / "results"
RESULT_FILE = RESULT_DIR / "crud_results.json"

TOTAL_RECORDS = 100_000
BATCH_SIZE = 1_000
REPEATS = 5
TIMEOUT = 300

COLLECTION = "benchmark_records"

ARANGO_URL = os.getenv(
    "ARANGO_URL", "http://localhost:8529"
).rstrip("/")

ARANGO_DB = os.getenv(
    "ARANGO_DB", "benchmark_k24"
)

ARANGO_USER = os.getenv(
    "ARANGO_ROOT_USER", "root"
)

ARANGO_PASSWORD = os.getenv(
    "ARANGO_ROOT_PASSWORD", ""
)

SURREAL_URL = os.getenv(
    "SURREAL_URL", "http://localhost:8000"
).rstrip("/")

SURREAL_USER = os.getenv(
    "SURREAL_ROOT_USER", "root"
)

SURREAL_PASSWORD = os.getenv(
    "SURREAL_ROOT_PASSWORD", ""
)

SURREAL_NS = os.getenv(
    "SURREAL_NS", "main"
)

SURREAL_DB = os.getenv(
    "SURREAL_DB", "benchmark_k24"
)


# =====================================================
# 2. SESSION DAN AUTENTIKASI
# =====================================================

session = requests.Session()

ARANGO_AUTH = (
    ARANGO_USER,
    ARANGO_PASSWORD
)

SURREAL_TOKEN = base64.b64encode(
    f"{SURREAL_USER}:{SURREAL_PASSWORD}".encode("utf-8")
).decode("ascii")

SURREAL_HEADERS = {
    "Authorization": f"Basic {SURREAL_TOKEN}",
    "surreal-ns": SURREAL_NS,
    "surreal-db": SURREAL_DB,
    "Content-Type": "text/plain"
}


# =====================================================
# 3. FUNGSI UMUM
# =====================================================

def check_response(response):
    """
    Memeriksa HTTP dan pesan error dari database.
    """

    if not response.ok:
        raise RuntimeError(
            f"HTTP {response.status_code}: "
            f"{response.text[:3000]}"
        )

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(
            f"Respons bukan JSON: {response.text[:1000]}"
        )

    if isinstance(data, dict):
        if data.get("error"):
            raise RuntimeError(str(data))

    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue

            if item.get("status") == "ERR":
                raise RuntimeError(str(item))

            if item.get("error"):
                raise RuntimeError(str(item))

    return data


def load_dataset():
    print("\nMembaca dataset...")

    if not DATASET_FILE.exists():
        raise FileNotFoundError(
            f"Dataset tidak ditemukan: {DATASET_FILE}"
        )

    records = []

    with open(
        DATASET_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:
            if line.strip():
                records.append(json.loads(line))

    if len(records) != TOTAL_RECORDS:
        raise ValueError(
            f"Jumlah dataset tidak sesuai. "
            f"Ditemukan {len(records):,}, "
            f"target {TOTAL_RECORDS:,}."
        )

    ids = [str(r["record_id"]) for r in records]

    if len(set(ids)) != TOTAL_RECORDS:
        raise ValueError("Ditemukan record_id duplikat.")

    print(f"Dataset berhasil dibaca: {len(records):,} record")

    return records


def chunks(data, size):
    for index in range(0, len(data), size):
        yield data[index:index + size]


def save_results(data):
    RESULT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        RESULT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"\nHasil tersimpan: {RESULT_FILE}")


def measure(function, *args):
    """
    Mengukur waktu menggunakan perf_counter.
    """

    start = time.perf_counter()

    result = function(*args)

    end = time.perf_counter()

    duration = end - start

    return round(duration, 6), result


# =====================================================
# 4. KONEKSI ARANGODB
# =====================================================

def arango_request(method, endpoint, **kwargs):

    url = (
        f"{ARANGO_URL}/_db/"
        f"{ARANGO_DB}/{endpoint}"
    )

    response = session.request(
        method,
        url,
        auth=ARANGO_AUTH,
        timeout=TIMEOUT,
        **kwargs
    )

    return check_response(response)


def arango_setup():

    print("Memeriksa collection ArangoDB...")

    url = (
        f"{ARANGO_URL}/_db/"
        f"{ARANGO_DB}/_api/collection"
    )

    response = session.post(
        url,
        auth=ARANGO_AUTH,
        json={
            "name": COLLECTION,
            "type": 2
        },
        timeout=TIMEOUT
    )

    if response.status_code in (200, 201, 409):
        print("Collection ArangoDB siap.")
        return

    check_response(response)


def arango_clear():

    query = f"""
        FOR doc IN {COLLECTION}
            REMOVE doc IN {COLLECTION}
    """

    arango_request(
        "POST",
        "_api/cursor",
        json={
            "query": query
        }
    )


def arango_count():

    query = f"""
        FOR doc IN {COLLECTION}
            COLLECT WITH COUNT INTO total
            RETURN total
    """

    result = arango_request(
        "POST",
        "_api/cursor",
        json={
            "query": query
        }
    )

    values = result.get("result", [])

    return int(values[0]) if values else 0


def arango_create(records):

    for batch in chunks(records, BATCH_SIZE):

        documents = []

        for record in batch:

            document = dict(record)

            document["_key"] = str(
                record["record_id"]
            )

            documents.append(document)

        query = """
            FOR doc IN @documents
                INSERT doc INTO benchmark_records
        """

        arango_request(
            "POST",
            "_api/cursor",
            json={
                "query": query,
                "bindVars": {
                    "documents": documents
                }
            }
        )


def arango_read():

    query = f"""
        FOR doc IN {COLLECTION}
            RETURN doc
    """

    result = arango_request(
        "POST",
        "_api/cursor",
        json={
            "query": query,
            "batchSize": BATCH_SIZE
        }
    )

    total = len(result.get("result", []))
    cursor_id = result.get("id")

    while result.get("hasMore"):

        if not cursor_id:
            raise RuntimeError(
                "Cursor ArangoDB tidak ditemukan."
            )

        result = arango_request(
            "PUT",
            f"_api/cursor/{cursor_id}"
        )

        total += len(result.get("result", []))
        cursor_id = result.get("id", cursor_id)

    if total != TOTAL_RECORDS:
        raise RuntimeError(
            f"READ ArangoDB: {total:,} record, "
            f"seharusnya {TOTAL_RECORDS:,}."
        )

    return total


def arango_update():

    query = f"""
        FOR doc IN {COLLECTION}
            UPDATE doc WITH {{
                benchmark_updated: true
            }} IN {COLLECTION}
    """

    arango_request(
        "POST",
        "_api/cursor",
        json={
            "query": query
        }
    )


def arango_delete():

    query = f"""
        FOR doc IN {COLLECTION}
            REMOVE doc IN {COLLECTION}
    """

    arango_request(
        "POST",
        "_api/cursor",
        json={
            "query": query
        }
    )


# =====================================================
# 5. KONEKSI SURREALDB
# =====================================================

def surreal_query(query):

    response = session.post(
        f"{SURREAL_URL}/sql",
        headers=SURREAL_HEADERS,
        data=query.encode("utf-8"),
        timeout=TIMEOUT
    )

    return check_response(response)


def surreal_literal(value):
    """
    Mengubah nilai Python menjadi literal SurrealQL.
    """

    if value is None:
        return "NONE"

    if value is True:
        return "true"

    if value is False:
        return "false"

    if isinstance(value, str):

        escaped = (
            value
            .replace("\\", "\\\\")
            .replace("'", "\\'")
        )

        return "'" + escaped + "'"

    if isinstance(value, (int, float)):
        return str(value)

    if isinstance(value, list):

        items = [
            surreal_literal(item)
            for item in value
        ]

        return "[" + ", ".join(items) + "]"

    if isinstance(value, dict):

        items = []

        for key, item in value.items():

            if not str(key).replace("_", "").isalnum():
                raise ValueError(
                    f"Nama field tidak valid: {key}"
                )

            items.append(
                f"{key}: {surreal_literal(item)}"
            )

        return "{ " + ", ".join(items) + " }"

    raise TypeError(
        f"Tipe data tidak didukung: {type(value)}"
    )


def surreal_setup():

    print("Memeriksa table SurrealDB...")

    surreal_query(
        f"""
        DEFINE TABLE IF NOT EXISTS {COLLECTION}
        SCHEMALESS;
        """
    )

    print("Table SurrealDB siap.")


def surreal_clear():

    surreal_query(
        f"DELETE {COLLECTION};"
    )


def surreal_count():

    result = surreal_query(
        f"""
        SELECT count() AS total
        FROM {COLLECTION}
        GROUP ALL;
        """
    )

    for statement in result:

        if not isinstance(statement, dict):
            continue

        rows = statement.get("result", [])

        if isinstance(rows, list) and rows:

            return int(rows[0].get("total", 0))

    return 0


def surreal_create(records):

    for batch in chunks(records, BATCH_SIZE):

        statements = []

        for record in batch:

            record_id = str(record["record_id"])

            if not record_id.replace("_", "").isalnum():
                raise ValueError(
                    f"record_id tidak valid: {record_id}"
                )

            content = surreal_literal(record)

            statement = (
                f"CREATE {COLLECTION}:{record_id} "
                f"CONTENT {content};"
            )

            statements.append(statement)

        query = "\n".join(statements)

        surreal_query(query)


def surreal_read():

    result = surreal_query(
        f"SELECT * FROM {COLLECTION};"
    )

    total = 0

    for statement in result:

        if not isinstance(statement, dict):
            continue

        rows = statement.get("result", [])

        if isinstance(rows, list):
            total += len(rows)

    if total != TOTAL_RECORDS:
        raise RuntimeError(
            f"READ SurrealDB: {total:,} record, "
            f"seharusnya {TOTAL_RECORDS:,}."
        )

    return total


def surreal_update():

    surreal_query(
        f"""
        UPDATE {COLLECTION}
        SET benchmark_updated = true;
        """
    )


def surreal_delete():

    surreal_query(
        f"DELETE {COLLECTION};"
    )


# =====================================================
# 6. VERIFIKASI DATA
# =====================================================

def verify_count(database, expected):

    if database == "ArangoDB":
        actual = arango_count()

    else:
        actual = surreal_count()

    if actual != expected:

        raise RuntimeError(
            f"Verifikasi {database} gagal. "
            f"Aktual: {actual:,}; "
            f"Target: {expected:,}."
        )

    return actual


# =====================================================
# 7. BENCHMARK DATABASE
# =====================================================

def run_database(name, records, functions):

    print("\n" + "=" * 60)
    print(f"BENCHMARK {name}")
    print("=" * 60)

    database_result = {
        "database": name,
        "repetitions": []
    }

    for repetition in range(1, REPEATS + 1):

        print(
            f"\n--- Pengulangan "
            f"{repetition}/{REPEATS} ---"
        )

        run = {
            "repetition": repetition
        }

        # ---------------------------------------------
        # Persiapan: kosongkan collection/table
        # ---------------------------------------------

        functions["delete"]()

        verify_count(name, 0)

        # ---------------------------------------------
        # CREATE
        # ---------------------------------------------

        print("Menjalankan CREATE...")

        duration, _ = measure(
            functions["create"],
            records
        )

        run["create_seconds"] = duration

        verify_count(name, TOTAL_RECORDS)

        print(
            f"CREATE: {duration:.6f} detik "
            f"| {TOTAL_RECORDS:,} record"
        )

        # ---------------------------------------------
        # READ
        # ---------------------------------------------

        print("Menjalankan READ...")

        duration, read_count = measure(
            functions["read"]
        )

        run["read_seconds"] = duration
        run["read_count"] = read_count

        print(
            f"READ: {duration:.6f} detik "
            f"| {read_count:,} record"
        )

        # ---------------------------------------------
        # UPDATE
        # ---------------------------------------------

        print("Menjalankan UPDATE...")

        duration, _ = measure(
            functions["update"]
        )

        run["update_seconds"] = duration

        print(
            f"UPDATE: {duration:.6f} detik"
        )

        # ---------------------------------------------
        # DELETE
        # ---------------------------------------------

        print("Menjalankan DELETE...")

        duration, _ = measure(
            functions["delete"]
        )

        run["delete_seconds"] = duration

        verify_count(name, 0)

        print(
            f"DELETE: {duration:.6f} detik"
        )

        run["status"] = "SUCCESS"

        database_result["repetitions"].append(run)

        print(
            f"Pengulangan {repetition} selesai."
        )

    return database_result


# =====================================================
# 8. STATISTIK
# =====================================================

def calculate_statistics(results):

    operations = [
        "create_seconds",
        "read_seconds",
        "update_seconds",
        "delete_seconds"
    ]

    summary = {}

    for database in results:

        name = database["database"]

        summary[name] = {}

        for operation in operations:

            values = [
                run[operation]
                for run in database["repetitions"]
            ]

            summary[name][operation] = {
                "mean_seconds": round(
                    statistics.mean(values), 6
                ),
                "median_seconds": round(
                    statistics.median(values), 6
                ),
                "min_seconds": round(
                    min(values), 6
                ),
                "max_seconds": round(
                    max(values), 6
                ),
                "all_runs": values
            }

    return summary


# =====================================================
# 9. PROGRAM UTAMA
# =====================================================

def main():

    print("=" * 60)
    print("BENCHMARK CRUD KELOMPOK 24")
    print("=" * 60)

    print(f"Dataset     : {TOTAL_RECORDS:,} record")
    print(f"Batch       : {BATCH_SIZE:,} record")
    print(f"Pengulangan : {REPEATS} kali")

    records = load_dataset()

    # Persiapan database
    arango_setup()
    surreal_setup()

    print("\nMemeriksa koneksi dan collection...")

    # Pastikan kedua database kosong.
    arango_clear()
    surreal_clear()

    verify_count("ArangoDB", 0)
    verify_count("SurrealDB", 0)

    print("Koneksi dan persiapan berhasil.")

    results = []

    # ---------------------------------------------
    # BENCHMARK ARANGODB
    # ---------------------------------------------

    arango_functions = {
        "create": arango_create,
        "read": arango_read,
        "update": arango_update,
        "delete": arango_delete
    }

    results.append(
        run_database(
            "ArangoDB",
            records,
            arango_functions
        )
    )

    # ---------------------------------------------
    # BENCHMARK SURREALDB
    # ---------------------------------------------

    surreal_functions = {
        "create": surreal_create,
        "read": surreal_read,
        "update": surreal_update,
        "delete": surreal_delete
    }

    results.append(
        run_database(
            "SurrealDB",
            records,
            surreal_functions
        )
    )

    # ---------------------------------------------
    # STATISTIK
    # ---------------------------------------------

    summary = calculate_statistics(results)

    output = {
        "project": "Kelompok24_NoSQL_Benchmark",
        "dataset": DATASET_FILE.name,
        "total_records": TOTAL_RECORDS,
        "batch_size": BATCH_SIZE,
        "repetitions": REPEATS,
        "collection": COLLECTION,
        "unit": "seconds",
        "results": results,
        "summary": summary
    }

    save_results(output)

    # ---------------------------------------------
    # TAMPILKAN RINGKASAN
    # ---------------------------------------------

    print("\n" + "=" * 60)
    print("RINGKASAN HASIL BENCHMARK")
    print("=" * 60)

    for database, operations in summary.items():

        print(f"\n{database}")

        for operation, values in operations.items():

            print(
                f"{operation:18} : "
                f"{values['mean_seconds']:.6f} detik"
            )

    print("\n" + "=" * 60)
    print("BENCHMARK SELESAI")
    print("=" * 60)

    print(f"File hasil: {RESULT_FILE}")


# =====================================================
# 10. EKSEKUSI
# =====================================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:

        print("\nBenchmark dihentikan oleh pengguna.")

    except Exception as error:

        print("\n" + "=" * 60)
        print("BENCHMARK GAGAL")
        print("=" * 60)

        print(f"Jenis error : {type(error).__name__}")
        print(f"Pesan       : {error}")

        print(
            "\nHasil pengulangan yang belum selesai "
            "tidak boleh dianggap berhasil."
        )

        raise
