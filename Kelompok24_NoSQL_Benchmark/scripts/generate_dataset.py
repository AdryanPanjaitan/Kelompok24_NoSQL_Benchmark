
import json
import random
import hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone

# ==========================================
# KONFIGURASI DATASET
# ==========================================

TOTAL_RECORDS = 100_000
SEED = 24024

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

DATASET_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = DATASET_DIR / "records_100k.jsonl"
METADATA_FILE = DATASET_DIR / "dataset_metadata.json"

rng = random.Random(SEED)

# ==========================================
# DATA SINTETIS
# ==========================================

FIRST_NAMES = [
    "Adryan", "Indah", "Budi", "Siti",
    "Andi", "Dewi", "Rizky", "Putri",
    "Fajar", "Nadia", "Dimas", "Rina"
]

LAST_NAMES = [
    "Pratama", "Saputra", "Wijaya", "Lestari",
    "Permata", "Ramadhan", "Kusuma", "Ananda",
    "Firmansyah", "Puspita"
]

CITIES = [
    "Medan", "Jakarta", "Bandung", "Surabaya",
    "Yogyakarta", "Semarang", "Makassar", "Palembang"
]

DEPARTMENTS = [
    "Informatika", "Sistem Informasi",
    "Manajemen", "Akuntansi",
    "Teknik Komputer", "Data Science"
]

TAGS = [
    "database", "nosql", "sql", "benchmark",
    "technology", "research", "student"
]

BASE_TIME = datetime(
    2026, 1, 1, 0, 0, 0,
    tzinfo=timezone.utc
)

# ==========================================
# GENERATOR
# ==========================================

def generate_record(index):
    first = rng.choice(FIRST_NAMES)
    last = rng.choice(LAST_NAMES)

    created_at = BASE_TIME + timedelta(minutes=index)

    return {
        "record_id": f"REC{index:06d}",
        "full_name": f"{first} {last}",
        "email": f"user{index:06d}@example.com",
        "age": rng.randint(18, 60),
        "city": rng.choice(CITIES),
        "department": rng.choice(DEPARTMENTS),
        "is_active": rng.choice([True, False]),
        "score": round(rng.uniform(50, 100), 2),
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "tags": rng.sample(TAGS, k=3)
    }

# ==========================================
# MENULIS DATASET JSONL
# ==========================================

print("Memulai pembuatan dataset...")
print(f"Target record: {TOTAL_RECORDS:,}")

sha256 = hashlib.sha256()

with OUTPUT_FILE.open("w", encoding="utf-8", newline="\n") as file:
    for index in range(1, TOTAL_RECORDS + 1):
        record = generate_record(index)

        line = json.dumps(
            record,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":")
        )

        file.write(line + "\n")
        sha256.update((line + "\n").encode("utf-8"))

        if index % 10000 == 0:
            print(f"Berhasil membuat {index:,} record")

# ==========================================
# METADATA DATASET
# ==========================================

metadata = {
    "project": "Kelompok24_NoSQL_Benchmark",
    "dataset_name": "records_100k",
    "total_records": TOTAL_RECORDS,
    "seed": SEED,
    "format": "JSONL",
    "encoding": "UTF-8",
    "schema": {
        "record_id": "string",
        "full_name": "string",
        "email": "string",
        "age": "integer",
        "city": "string",
        "department": "string",
        "is_active": "boolean",
        "score": "float",
        "created_at": "ISO-8601 UTC string",
        "tags": "array of strings"
    },
    "sha256": sha256.hexdigest()
}

METADATA_FILE.write_text(
    json.dumps(metadata, indent=4, ensure_ascii=False),
    encoding="utf-8"
)

print("\n================================")
print("DATASET BERHASIL DIBUAT")
print("================================")
print(f"Total record : {TOTAL_RECORDS:,}")
print(f"File         : {OUTPUT_FILE}")
print(f"Metadata     : {METADATA_FILE}")
print(f"SHA-256      : {sha256.hexdigest()}")
print("================================")
