
import json
import hashlib
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "dataset" / "records_100k.jsonl"
META = BASE / "dataset" / "dataset_metadata.json"

REQUIRED = {
    "record_id", "full_name", "email", "age",
    "city", "department", "is_active",
    "score", "created_at", "tags"
}

ids = set()
emails = set()
digest = hashlib.sha256()
errors = []

count = 0

with DATA.open("r", encoding="utf-8") as file:
    for line_number, line in enumerate(file, 1):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            errors.append(f"JSON tidak valid: baris {line_number}")
            continue

        count += 1
        digest.update(line.encode("utf-8"))

        if set(obj.keys()) != REQUIRED:
            errors.append(f"Struktur salah: baris {line_number}")

        rid = obj.get("record_id")
        email = obj.get("email")

        if rid in ids:
            errors.append(f"ID duplikat: {rid}")
        ids.add(rid)

        if email in emails:
            errors.append(f"Email duplikat: {email}")
        emails.add(email)

        if not isinstance(obj.get("age"), int):
            errors.append(f"Age bukan integer: {rid}")

        if not isinstance(obj.get("score"), float):
            errors.append(f"Score bukan float: {rid}")

        if not isinstance(obj.get("is_active"), bool):
            errors.append(f"Status bukan boolean: {rid}")

        if not isinstance(obj.get("tags"), list) or len(obj.get("tags", [])) != 3:
            errors.append(f"Tags tidak valid: {rid}")

with META.open("r", encoding="utf-8") as file:
    metadata = json.load(file)

actual_hash = digest.hexdigest()
expected_hash = metadata["sha256"]

print("\n========== VALIDASI DATASET ==========")
print("Jumlah record :", count)
print("ID unik       :", len(ids))
print("Email unik    :", len(emails))
print("SHA-256 cocok :", actual_hash == expected_hash)
print("Jumlah error  :", len(errors))

if errors:
    print("\nContoh kesalahan:")
    for error in errors[:10]:
        print("-", error)

success = (
    count == 100000
    and len(ids) == count
    and len(emails) == count
    and actual_hash == expected_hash
    and len(errors) == 0
)

print("\nSTATUS:", "LULUS" if success else "GAGAL")

if not success:
    raise SystemExit(1)
