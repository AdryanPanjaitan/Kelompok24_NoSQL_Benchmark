# Benchmark ArangoDB vs SurrealDB (Kelompok 24)

Mata kuliah 12S3102 Basis Data Lanjut, Institut Teknologi Del.
Adryan Julianto Panjaitan (12S24013) dan Indah Elsadai Nainggolan (12S24046).

## Lingkungan
- ArangoDB 3.12.14 (batas memori 3 GiB), container `kelompok24-arangodb`, port 8529
- SurrealDB 4.1.0 (batas memori 2 GiB), container `kelompok24-surrealdb`, port 8000
- Windows, AMD Ryzen 5 7535HS, RAM 16 GB, SSD, Docker Desktop, Python 3.14

## Isi repositori
| Folder | Isi |
|---|---|
| `scripts/` | Skrip sesi awal (mengakses `localhost`) |
| `scripts_v2/` | Skrip pengujian ulang (`127.0.0.1`), hasilnya dipakai di laporan |
| `results_v2/` | Hasil mentah pengujian ulang |
| `dataset/` | Metadata dataset; file data dibuat ulang dengan skrip |

## Menjalankan ulang
1. Salin `.env.example` menjadi `.env`, lalu isi password.
2. `py -m pip install -r requirements.txt`
3. Jalankan kedua container dengan nama, versi, dan batas memori di atas.
4. Buat database `benchmark_k24` dan collection `records` di ArangoDB, serta namespace `main` dan database `benchmark_k24` di SurrealDB.
5. Buat dan validasi dataset:
   `py scripts/generate_dataset.py` lalu `py scripts/validate_dataset.py`
6. Jalankan `scripts_v2\JALANKAN_SEMUA.bat`.
   **Perhatian:** data di `records` pada kedua database dihapus lalu diimpor ulang. Hasil di `results_v2/` ditimpa.

SHA-256 dataset: `e7c0f6f768b84e2e313d50c55612aa6b9d140dd53abe2a12a0a87708c435b105`

## Sesi awal dan pengujian ulang
Pada sesi awal, akses lewat `localhost` menambah jeda sekitar 2 detik per koneksi baru, sehingga waktu import dan query tidak menggambarkan kecepatan database. Laporan memakai hasil pengujian ulang.

## Batasan
Penulisan SurrealDB memakai satu pernyataan `CREATE` per record, ArangoDB memakai cara massal. Latensi p95/p99 dan ukuran penyimpanan tidak diukur.

## Pengujian tambahan dan autentikasi

- `scripts_v2/benchmark_tambahan.py`: import 3×, read by key, p95/p99, throughput, ukuran direktori data. **Menghapus dan mengimpor ulang** data `records`. Hasil: `results_v2/extra_results.json`.
- `scripts_v2/cek_login.py`: membandingkan login password dan token pada SurrealDB (hanya membaca). Hasil: `results_v2/auth_results.json`.

`docker-compose.yml` disusun ulang dari `docker inspect` kontainer pengujian dan belum dijalankan. Jangan jalankan selagi kontainer `kelompok24-*` yang lama masih ada, karena namanya sama.
