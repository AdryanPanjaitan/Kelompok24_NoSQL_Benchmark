
import json
import os
import base64
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

TOTAL_TARGET = 100_000
DATASET_FILE = Path("dataset/records_100k.jsonl")
RESULT_DIR = Path("results")
RESULT_DIR.mkdir(exist_ok=True)

def read_dataset():
    with open(DATASET_FILE, encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def get_auth(password):
    token = base64.b64encode(
        f"root:{password}".encode()
    ).decode()
    return {"Authorization": f"Basic {token}"}


def check_arango(password):
    headers = get_auth(password)
    url = "http://localhost:8529/_db/benchmark_k24/_api/cursor"

    query = """
    FOR d IN records
        SORT d.record_id
        RETURN UNSET(d, "_key", "_id", "_rev")
    """

    response = requests.post(
        url,
        headers=headers,
        json={
            "query": query,
            "batchSize": 1000
        },
        timeout=300
    )

    if not response.ok:
        raise RuntimeError(
            f"ArangoDB Error {response.status_code}: "
            f"{response.text}"
        )

    payload = response.json()
    data = payload.get("result", [])

    while payload.get("hasMore"):
        cursor_id = payload["id"]

        response = requests.put(
            f"{url}/{cursor_id}",
            headers=headers,
            timeout=300
        )

        if not response.ok:
            raise RuntimeError(
                f"ArangoDB Cursor Error "
                f"{response.status_code}: {response.text}"
            )

        payload = response.json()
        data.extend(payload.get("result", []))

    return data

def check_surreal(password):
    headers = get_auth(password)
    headers.update({
        "surreal-ns": "main",
        "surreal-db": "benchmark_k24",
        "Accept": "application/json"
    })

    query = """
    SELECT record_id, full_name, email, age, city,
           department, is_active, score, created_at, tags
    FROM records ORDER BY record_id;
    """

    response = requests.post(
        "http://localhost:8000/sql",
        headers=headers,
        data=query.encode("utf-8"),
        timeout=300
    )
    response.raise_for_status()

    results = response.json()
    return results[-1]["result"]

def normalize(records):
    return {
        item["record_id"]: {
            key: item.get(key)
            for key in [
                "record_id", "full_name", "email", "age",
                "city", "department", "is_active",
                "score", "created_at", "tags"
            ]
        }
        for item in records
    }

def main():
    arango_password = os.getenv("ARANGO_ROOT_PASSWORD")
    surreal_password = os.getenv("SURREAL_ROOT_PASSWORD")

    if not arango_password or not surreal_password:
        raise ValueError("Password database tidak ditemukan di .env")

    print("Membaca dataset sumber...")
    source = normalize(read_dataset())

    print("Memeriksa ArangoDB...")
    arango = normalize(check_arango(arango_password))

    print("Memeriksa SurrealDB...")
    surreal = normalize(check_surreal(surreal_password))

    missing_arango = set(source) - set(arango)
    missing_surreal = set(source) - set(surreal)

    mismatch_arango = [
        key for key in source.keys() & arango.keys()
        if source[key] != arango[key]
    ]

    mismatch_surreal = [
        key for key in source.keys() & surreal.keys()
        if source[key] != surreal[key]
    ]

    result = {
        "target": TOTAL_TARGET,
        "source_count": len(source),
        "arango_count": len(arango),
        "surreal_count": len(surreal),
        "arango_unique_ids": len(arango),
        "surreal_unique_ids": len(surreal),
        "arango_missing_ids": len(missing_arango),
        "surreal_missing_ids": len(missing_surreal),
        "arango_mismatches": len(mismatch_arango),
        "surreal_mismatches": len(mismatch_surreal),
        "status": "LULUS" if (
            len(source) == TOTAL_TARGET
            and len(arango) == TOTAL_TARGET
            and len(surreal) == TOTAL_TARGET
            and not missing_arango
            and not missing_surreal
            and not mismatch_arango
            and not mismatch_surreal
        ) else "GAGAL"
    }

    output = RESULT_DIR / "integrity_results.json"
    output.write_text(
        json.dumps(result, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\n===== HASIL VERIFIKASI =====")
    print(json.dumps(result, indent=4, ensure_ascii=False))
    print(f"\nHasil disimpan: {output}")

if __name__ == "__main__":
    main()
