
import argparse
import json
import subprocess
import sys
import time
import statistics
from datetime import datetime
from pathlib import Path

CONTAINERS = [
    "kelompok24-arangodb",
    "kelompok24-surrealdb"
]

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def parse_memory(value):
    """Convert Docker memory values to MiB."""
    value = value.strip().lower()

    units = {
        "b": 1 / (1024 * 1024),
        "kib": 1 / 1024,
        "kb": 1 / 1024,
        "mib": 1,
        "mb": 1,
        "gib": 1024,
        "gb": 1024
    }

    for unit in sorted(units, key=len, reverse=True):
        if value.endswith(unit):
            number = float(value[:-len(unit)].strip())
            return number * units[unit]

    raise ValueError(f"Unknown memory unit: {value}")


def docker_stats():
    command = [
        "docker", "stats", "--no-stream",
        "--format", "{{json .}}",
        *CONTAINERS
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8"
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())

    data = {}

    for line in result.stdout.splitlines():
        if not line.strip():
            continue

        item = json.loads(line)
        name = item["Name"]

        memory_used = item["MemUsage"].split("/")[0].strip()

        data[name] = {
            "cpu_percent": float(
                item["CPUPerc"].replace("%", "").strip()
            ),
            "memory_mib": parse_memory(memory_used),
            "memory_percent": float(
                item["MemPerc"].replace("%", "").strip()
            ),
            "pids": int(item["PIDs"]),
            "memory_raw": item["MemUsage"]
        }

    for container in CONTAINERS:
        if container not in data:
            raise RuntimeError(
                f"Container tidak ditemukan: {container}"
            )

    return data


def summarize(samples):
    summary = {}

    for container in CONTAINERS:
        cpu = [
            s["databases"][container]["cpu_percent"]
            for s in samples
        ]

        memory = [
            s["databases"][container]["memory_mib"]
            for s in samples
        ]

        summary[container] = {
            "cpu_percent": {
                "average": statistics.mean(cpu),
                "minimum": min(cpu),
                "maximum": max(cpu)
            },
            "memory_mib": {
                "average": statistics.mean(memory),
                "minimum": min(memory),
                "maximum": max(memory)
            }
        }

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark CPU dan RAM Docker"
    )

    parser.add_argument("--label", required=True)

    args_list = sys.argv[1:]

    if "--" not in args_list:
        parser.error(
            "Perintah benchmark harus diberikan setelah tanda --"
        )

    separator = args_list.index("--")

    options = args_list[:separator]
    workload = args_list[separator + 1:]

    args = parser.parse_args(options)

    if not workload:
        parser.error("Perintah workload kosong")

    RESULTS.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("BENCHMARK RESOURCE - KELOMPOK 24")
    print("=" * 60)

    print(f"Label workload : {args.label}")
    print(f"Perintah       : {' '.join(workload)}")
    print("Sampling       : 1 detik")
    print("Database       : ArangoDB dan SurrealDB")

    print("\nMemeriksa container...")

    docker_stats()

    print("Kedua container siap.")
    print("\nMemulai workload dan pemantauan resource...\n")

    samples = []
    start_time = time.monotonic()
    next_sample = start_time

    process = subprocess.Popen(workload, cwd=ROOT)

    try:
        while True:
            now = time.monotonic()

            if now >= next_sample:
                stats = docker_stats()

                elapsed = now - start_time

                samples.append({
                    "timestamp": datetime.now().astimezone().isoformat(),
                    "elapsed_seconds": round(elapsed, 3),
                    "databases": stats
                })

                print(
                    f"Sampel {len(samples):04d} | "
                    f"ArangoDB CPU: "
                    f"{stats[CONTAINERS[0]]['cpu_percent']:.2f}% | "
                    f"RAM: "
                    f"{stats[CONTAINERS[0]]['memory_mib']:.2f} MiB | "
                    f"SurrealDB CPU: "
                    f"{stats[CONTAINERS[1]]['cpu_percent']:.2f}% | "
                    f"RAM: "
                    f"{stats[CONTAINERS[1]]['memory_mib']:.2f} MiB"
                )

                next_sample += 1

            if process.poll() is not None:
                break

            time.sleep(0.05)

    except KeyboardInterrupt:
        print("\nPemantauan dihentikan pengguna.")
        process.terminate()
        process.wait()

    finally:
        duration = time.monotonic() - start_time

    if not samples:
        print("Tidak ada sampel resource yang berhasil direkam.")
        return

    exit_code = process.returncode

    result = {
        "project": "Kelompok24_NoSQL_Benchmark",
        "label": args.label,
        "dataset_records": 100000,
        "planned_repetitions": 5,
        "sampling_interval_seconds": 1,
        "measurement_duration_seconds": round(duration, 3),
        "sample_count": len(samples),
        "workload_command": workload,
        "workload_exit_code": exit_code,
        "status": "SUCCESS" if exit_code == 0 else "WORKLOAD_ERROR",
        "summary": summarize(samples),
        "samples": samples
    }

    output = RESULTS / f"resource_results_{args.label}.json"

    with output.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=4, ensure_ascii=False)

    print("\n" + "=" * 60)
    print("HASIL PENGUKURAN RESOURCE")
    print("=" * 60)

    for container, values in result["summary"].items():
        print(f"\n{container}")

        print(
            "CPU rata-rata : "
            f"{values['cpu_percent']['average']:.3f}%"
        )

        print(
            "RAM rata-rata : "
            f"{values['memory_mib']['average']:.2f} MiB"
        )

    print("\nJumlah sampel :", len(samples))
    print("Exit code     :", exit_code)
    print("File hasil    :", output)

    print("\nPEMANTAUAN SELESAI")


if __name__ == "__main__":
    main()
