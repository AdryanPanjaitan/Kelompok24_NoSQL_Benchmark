
import json
import base64
import time
import urllib.request
import urllib.error
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "dataset" / "records_100k.jsonl"
ENV = BASE / ".env"

BATCH_SIZE = 1000
ARANGO_URL = "http://localhost:8529"
SURREAL_URL = "http://localhost:8000"

def read_env():
    values = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values

def request(url, method="POST", body=None, headers=None):
    req = urllib.request.Request(
        url,
        data=body,
        headers=headers or {},
        method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"HTTP {e.code}: {e.read().decode('utf-8')}"
        )

def load_dataset():
    records = []
    with DATA.open("r", encoding="utf-8") as f:
        for line in f:
            records.append(json.loads(line))
    if len(records) != 100000:
        raise RuntimeError("Jumlah dataset bukan 100.000")
    return records

def import_arango(records, password):
    print("\n=== IMPORT ARANGODB ===")

    token = base64.b64encode(
        f"root:{password}".encode()
    ).decode()

    headers = {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/x-ndjson"
    }

    start = time.perf_counter()

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i:i + BATCH_SIZE]

        documents = []
        for record in batch:
            doc = dict(record)
            doc["_key"] = doc["record_id"]
            documents.append(
                json.dumps(doc, ensure_ascii=False)
            )

        body = ("\n".join(documents) + "\n").encode("utf-8")

        url = (
            f"{ARANGO_URL}/_db/benchmark_k24/"
            "_api/import?collection=records"
            "&type=documents&onDuplicate=error"
        )

        result = json.loads(request(
            url, body=body, headers=headers
        ))

        if result.get("errors", 0) > 0:
            raise RuntimeError(str(result))

        done = min(i + BATCH_SIZE, len(records))
        print(f"ArangoDB: {done:,}/100,000")

    elapsed = time.perf_counter() - start
    print(f"Durasi ArangoDB: {elapsed:.3f} detik")
    return elapsed

def import_surreal(records, password):
    print("\n=== IMPORT SURREALDB ===")

    token = base64.b64encode(
        f"root:{password}".encode()
    ).decode()

    headers = {
        "Authorization": f"Basic {token}",
        "Content-Type": "text/plain",
        "Accept": "application/json",
        "surreal-ns": "main",
        "surreal-db": "benchmark_k24"
    }

    start = time.perf_counter()

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i:i + BATCH_SIZE]

        statements = []
        for record in batch:
            rid = record["record_id"]

            if not rid.replace("_", "").isalnum():
                raise RuntimeError(f"ID tidak valid: {rid}")

            content = json.dumps(
                record, ensure_ascii=False
            )

            statements.append(
                f"CREATE records:{rid} CONTENT {content};"
            )

        body = "\n".join(statements).encode("utf-8")

        result = request(
            f"{SURREAL_URL}/sql",
            body=body,
            headers=headers
        )

        if '"status":"ERR"' in result or '"status": "ERR"' in result:
            raise RuntimeError(result[:3000])

        done = min(i + BATCH_SIZE, len(records))
        print(f"SurrealDB: {done:,}/100,000")

    elapsed = time.perf_counter() - start
    print(f"Durasi SurrealDB: {elapsed:.3f} detik")
    return elapsed

def main():
    print("MEMUAT KONFIGURASI...")
    config = read_env()

    if "SURREAL_ROOT_PASSWORD" not in config:
        raise RuntimeError("SURREAL_ROOT_PASSWORD tidak ditemukan di .env")

    if "ARANGO_ROOT_PASSWORD" not in config:
        raise RuntimeError("ARANGO_ROOT_PASSWORD tidak ditemukan di .env")

    records = load_dataset()
    print(f"Dataset dimuat: {len(records):,} record")

    print("\nPERINGATAN:")
    print("Pastikan collection records dan table records")
    print("di kedua database masih kosong.")

    input("Tekan ENTER untuk memulai import...")

    arango_time = import_arango(
        records, config["ARANGO_ROOT_PASSWORD"]
    )

    surreal_time = import_surreal(
        records, config["SURREAL_ROOT_PASSWORD"]
    )

    print("\n========== HASIL IMPORT ==========")
    print(f"ArangoDB : {arango_time:.3f} detik")
    print(f"SurrealDB: {surreal_time:.3f} detik")
    print("Target masing-masing: 100.000 record")
    print("Import selesai. Verifikasi jumlah record diperlukan.")

    result = {
        "dataset": "records_100k",
        "target_records": 100000,
        "batch_size": BATCH_SIZE,
        "arangodb_import_seconds": arango_time,
        "surrealdb_import_seconds": surreal_time
    }

    output = BASE / "results" / "import_results.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        json.dumps(result, indent=4),
        encoding="utf-8"
    )

    print(f"Hasil disimpan: {output}")

if __name__ == "__main__":
    main()
