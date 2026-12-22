"""Mengosongkan koleksi/tabel 'records' di kedua database sebelum import ulang."""
from pathlib import Path
import requests
from dotenv import dotenv_values

cfg = dotenv_values(Path(__file__).resolve().parent.parent / ".env")

if input("Semua data di 'records' akan DIHAPUS. Ketik HAPUS: ") != "HAPUS":
    raise SystemExit("Dibatalkan.")

r = requests.put(
    "http://127.0.0.1:8529/_db/benchmark_k24/_api/collection/records/truncate",
    auth=("root", cfg["ARANGO_ROOT_PASSWORD"]), timeout=300)
r.raise_for_status()

r = requests.post(
    "http://127.0.0.1:8000/sql",
    auth=("root", cfg["SURREAL_ROOT_PASSWORD"]),
    headers={"Accept": "application/json", "surreal-ns": "main",
             "surreal-db": "benchmark_k24"},
    data="DELETE records RETURN NONE;", timeout=300)
r.raise_for_status()
if any(x.get("status") == "ERR" for x in r.json()):
    raise SystemExit(r.text)
print("Selesai. 'records' sudah kosong di kedua database.")
