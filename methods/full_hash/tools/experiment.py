"""Benchmark full_hash using the team's existing shared D1-D8 datasets.

Generate once with tools/generate_dataset.py. This runner only reads datasets.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))
from generate_dataset import verify


def save_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def capture(command):
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=15, cwd=REPO)
        return (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_info(build_dir, exe):
    """Check the Release cache and require the measured binary to match that build."""
    cache = build_dir / "CMakeCache.txt"
    entries = {}
    for line in cache.read_text(encoding="utf-8").splitlines():
        if line.startswith(("#", "//")) or "=" not in line or ":" not in line.split("=", 1)[0]:
            continue
        key, value = line.split("=", 1)
        entries[key.split(":", 1)[0]] = value
    if entries.get("CMAKE_BUILD_TYPE", "").lower() != "release":
        raise ValueError("Benchmark requires a single-config CMAKE_BUILD_TYPE=Release build")
    filename = "dedup_full.exe" if os.name == "nt" else "dedup_full"
    binaries = [build_dir / filename, build_dir / "methods/full_hash" / filename]
    if not any(binary.is_file() and digest(binary) == digest(exe) for binary in binaries):
        raise ValueError("Measured executable does not match dedup_full in --build-dir")
    selected = {k: v for k, v in entries.items()
                if k.startswith("CMAKE_CXX_") or k in
                ("CMAKE_BUILD_TYPE", "OPENSSL_CRYPTO_LIBRARY", "OpenMP_CXX_FLAGS")}
    return selected, capture([entries["CMAKE_CXX_COMPILER"], "--version"])


def run(exe, root, expected, threads, schedule, output, timeout):
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(exe), "--input", str(root), "--threads", str(threads),
               "--output", str(output), "--schedule", schedule]
    start = time.perf_counter()
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    duration = time.perf_counter() - start
    if completed.returncode:
        raise RuntimeError(f"Detector failed ({completed.returncode}): {completed.stderr}")
    payload = json.loads(output.read_text(encoding="utf-8"))
    if (payload.get("schema_version") != "1.0" or payload.get("method") != "full_hash"
            or type(payload.get("threads")) is not int or payload["threads"] != threads
            or payload.get("errors") != [] or payload.get("duplicate_groups") != expected):
        raise RuntimeError(f"Incorrect output; no timing may be reported: {output}")
    metrics = payload["metrics"]
    if metrics["threads_actual"] != threads or metrics["schedule"] != schedule:
        raise RuntimeError("Runtime thread count/schedule differs from benchmark configuration")
    return duration, metrics


def benchmark(args):
    if args.runs < 5 or not args.threads or 1 not in args.threads or any(n < 1 for n in args.threads):
        raise ValueError("Use at least 5 runs, positive threads and a 1-thread baseline")
    if args.timeout < 1:
        raise ValueError("Timeout must be positive")
    threads = sorted(set(args.threads))
    schedules = list(dict.fromkeys(args.schedules))
    exe = args.exe.resolve(strict=True)
    root = args.root.resolve(strict=True)
    output = args.output.resolve()
    if output == root or root in output.parents or output in root.parents:
        raise ValueError("Results and shared dataset suite must not contain each other")
    if output.exists():
        raise ValueError("Result directory must not already exist; choose a new path")
    build_dir = (args.build_dir or exe.parent).resolve(strict=True)
    build, compiler = build_info(build_dir, exe)
    manifest_path = root / "manifest.json"
    manifest_hash = digest(manifest_path)
    # Exact byte-content oracle and full inventory verification, not detector hashes.
    manifest = verify(root)
    names = args.datasets or sorted(manifest["datasets"])
    if len(set(names)) != len(names) or any(name not in manifest["datasets"] for name in names):
        raise ValueError("Dataset names must be unique entries from the shared manifest")
    if not names:
        raise ValueError("No datasets selected")
    output.mkdir(parents=True)
    save_json(output / "manifest.json", manifest)
    source_files = [
        "methods/full_hash/src/full_hash.cpp", "methods/full_hash/src/main.cpp",
        "methods/full_hash/include/full_hash.hpp", "methods/full_hash/CMakeLists.txt",
        "methods/full_hash/tools/experiment.py", "tools/generate_dataset.py",
    ]
    environment = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "python": sys.version,
        "cpu": capture(["lscpu"]), "compiler": compiler,
        "cmake": capture(["cmake", "--version"]), "cmake_cache": build,
        "openssl": capture(["openssl", "version"]),
        "build": "Release; executable checked against --build-dir",
        "dataset_root": str(root), "dataset_filesystem": capture(["df", "-T", str(root)]),
        "result_filesystem": capture(["df", "-T", str(output)]),
        "storage_note": args.storage_note,
        "dataset_manifest_sha256": manifest_hash,
        "shared_generator": manifest["generator"], "seed": manifest["seed"],
        "datasets": names, "executable": str(exe), "executable_sha256": digest(exe),
        "source_sha256": {name: digest(REPO / name) for name in source_files},
        "base_commit": capture(["git", "rev-parse", "HEAD"]),
        "cache": "one warm-up per configuration; warm-cache; no cache dropping",
        "runs": args.runs, "requested_threads": threads, "schedules": schedules,
        "timing": "perf_counter around subprocess; includes startup through completed JSON",
        "omp_environment": {k: v for k, v in os.environ.items()
                            if k.startswith(("OMP_", "GOMP_", "KMP_"))},
    }
    save_json(output / "environment.json", environment)
    raw = []
    for name in names:
        case = manifest["datasets"][name]
        for schedule in schedules:
            for count in threads:
                directory = output / name / schedule
                run(exe, root / name, case["duplicate_groups"], count, schedule,
                    directory / f"threads_{count}_warmup.json", args.timeout)
                for number in range(1, args.runs + 1):
                    seconds, metrics = run(
                        exe, root / name, case["duplicate_groups"], count, schedule,
                        directory / f"threads_{count}_run_{number:02d}.json", args.timeout)
                    raw.append({"dataset": name, "schedule": schedule, "threads": count,
                                "run": number, "total_s": seconds, "correct": True, **metrics})
                write_csv(output / "raw.csv", raw)
                print(f"PASS {name} {schedule} threads={count}", flush=True)
    # Do not publish a summary if dataset bytes/inventory/manifest changed.
    verify(root)
    if digest(manifest_path) != manifest_hash:
        raise RuntimeError("Shared manifest changed during benchmark; no summary produced")
    grouped = defaultdict(list)
    for row in raw:
        grouped[(row["dataset"], row["schedule"], row["threads"])].append(row)
    summary = []
    for (name, schedule, count), rows in grouped.items():
        times = [row["total_s"] for row in rows]
        baseline = statistics.median(row["total_s"] for row in grouped[(name, schedule, 1)])
        median = statistics.median(times)
        case = manifest["datasets"][name]
        summary.append({
            "dataset": name, "schedule": schedule, "threads": count,
            "files": case["files"], "total_bytes": case["total_bytes"],
            "runs": len(rows), "median_total_s": median, "min_s": min(times), "max_s": max(times),
            "stdev_s": statistics.stdev(times), "speedup": baseline / median,
            "efficiency_percent": baseline / median / count * 100,
            "median_hash_ms": statistics.median(row["hash_ms"] for row in rows), "correct": True,
        })
    write_csv(output / "summary.csv", summary)
    environment["finished_utc"] = datetime.now(timezone.utc).isoformat()
    environment["dataset_verified_after"] = True
    save_json(output / "environment.json", environment)
    print(f"Complete: {len(raw)} measured runs, shared dataset verified unchanged.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", "--dataset-root", dest="root", type=Path, default=REPO / "datasets/common")
    parser.add_argument("--build-dir", type=Path, help="Release build directory; default: executable parent")
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--schedules", nargs="+", choices=["static", "dynamic"], default=["static", "dynamic"])
    parser.add_argument("--datasets", nargs="+", help="Default: all entries in shared manifest")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--storage-note", default="Drive model/type not measured; see filesystem metadata")
    args = parser.parse_args()
    try:
        benchmark(args)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"full_hash experiment: {error}\n")


if __name__ == "__main__":
    main()
