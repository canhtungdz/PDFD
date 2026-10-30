"""Benchmark multi_stage on shared datasets; generate remains a compatibility command."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time


# Resolve shared tooling from this checkout, independent of the terminal working directory.
SHARED_TOOLS = Path(__file__).resolve().parents[3] / "tools"
sys.path.insert(0, str(SHARED_TOOLS))
from generate_dataset import add_generator_arguments, generate, oracle, write_json


def cache_info(build_dir):
    cache = build_dir / "CMakeCache.txt"
    if not cache.is_file():
        raise ValueError("CMakeCache.txt not found; pass --build-dir for the Release build")
    values = {}
    for line in cache.read_text().splitlines():
        if line.startswith(("#", "//")) or "=" not in line or ":" not in line.split("=", 1)[0]:
            continue
        key, value = line.split("=", 1)
        values[key.split(":", 1)[0]] = value
    if values.get("CMAKE_BUILD_TYPE", "").lower() != "release":
        raise ValueError("Benchmark requires CMAKE_BUILD_TYPE=Release")
    selected = {key: value for key, value in values.items()
                if key.startswith("CMAKE_CXX_") or key in ("CMAKE_BUILD_TYPE", "OPENSSL_CRYPTO_LIBRARY", "OPENSSL_INCLUDE_DIR", "OpenMP_CXX_FLAGS")}
    compiler = subprocess.run([values["CMAKE_CXX_COMPILER"], "--version"], text=True, capture_output=True, check=True)
    return selected, compiler.stdout.strip()


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def benchmark(args):
    if args.repeats < 5:
        raise ValueError("Use at least 5 measured runs (7 recommended)")
    if 1 not in args.threads or any(value < 1 for value in args.threads):
        raise ValueError("Thread counts must be positive and include 1 as the speedup baseline")
    threads = sorted(set(args.threads))
    executable = args.exe.resolve(strict=True)
    dataset_root = args.root.resolve(strict=True)
    manifest = json.loads((dataset_root / "manifest.json").read_text(encoding="utf-8"))
    datasets = args.datasets or sorted(manifest["datasets"])
    if any(name not in manifest["datasets"] for name in datasets):
        raise ValueError("Unknown dataset name")
    build, compiler = cache_info((args.build_dir or executable.parent).resolve())
    for name in datasets:
        groups, inventory = oracle(dataset_root / name)
        reference = manifest["datasets"][name]
        if groups != reference["duplicate_groups"] or inventory != reference["inventory"]:
            raise ValueError(f"Dataset differs from generated manifest: {name}")
    output = args.output.resolve()
    # Never put generated results under any benchmark input directory.
    for name in datasets:
        if output == dataset_root / name or dataset_root / name in output.parents:
            raise ValueError("Benchmark output must be outside all input datasets")
    output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "started_utc": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
        "machine": platform.machine(), "cpu_logical_count": os.cpu_count(), "python": sys.version,
        "storage_note": args.storage_note, "dataset_device_id": os.stat(dataset_root).st_dev,
        "compiler": compiler, "cmake": build, "seed": manifest["seed"],
        "generator": manifest["generator"], "datasets": datasets, "threads": threads,
        "repeats": args.repeats, "warmup_runs_per_configuration": 1, "cache_policy": "warm-cache",
        "executable": str(executable), "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "dataset_root": str(dataset_root),
        "openmp_environment": {key: value for key, value in os.environ.items() if key.startswith(("OMP_", "GOMP_", "KMP_"))},
        "timer": "time.perf_counter around subprocess; includes process startup and completed JSON output",
    }
    write_json(output / "metadata.json", metadata)
    raw, summaries = [], []
    for name in datasets:
        expected = manifest["datasets"][name]["duplicate_groups"]
        baseline = None
        for count in threads:
            target = output / name
            target.mkdir(exist_ok=True)
            samples = []
            for run in range(args.repeats + 1):
                filename = "warmup.json" if run == 0 else f"run_{run:02}.json"
                destination = target / f"threads_{count}_{filename}"
                command = [str(executable), "--input", str(dataset_root / name), "--threads", str(count), "--output", str(destination)]
                started = time.perf_counter()
                completed = subprocess.run(command, text=True, capture_output=True, timeout=args.timeout)
                seconds = time.perf_counter() - started
                if completed.returncode:
                    raise RuntimeError(f"Benchmark failed: {command}\n{completed.stderr}")
                result = json.loads(destination.read_text(encoding="utf-8"))
                if (result.get("schema_version") != "1.0" or result.get("method") != "multi_stage"
                        or result.get("threads") != count or result.get("errors") != []
                        or result.get("duplicate_groups") != expected):
                    raise RuntimeError(f"Incorrect result; timings must not be reported: {destination}")
                if run:
                    metrics = result["metrics"]
                    row = {"dataset": name, "threads": count, "run": run, "seconds": seconds,
                           "correct": True, "threads_actual": result["threads_actual"], "bytes_read": metrics["bytes_read"],
                           "scan_ms": metrics["scan_ms"], "validation_ms": metrics["validation_ms"]}
                    row.update({stage["name"] + "_ms": stage["milliseconds"] for stage in metrics["stages"]})
                    raw.append(row)
                    samples.append(seconds)
            median = statistics.median(samples)
            if count == 1:
                baseline = median
            summaries.append({"dataset": name, "threads": count, "files": manifest["datasets"][name]["files"],
                              "total_bytes": manifest["datasets"][name]["total_bytes"], "repeats": args.repeats,
                              "median_seconds": median, "min_seconds": min(samples), "max_seconds": max(samples),
                              "stdev_seconds": statistics.stdev(samples), "speedup": baseline / median,
                              "efficiency_percent": baseline / median / count * 100, "correct": True})
            # Persist completed configurations, but only write summary.csv after the whole run succeeds.
            write_csv(output / "raw.csv", raw)
            print(f"{name}: threads={count}, median={median:.6f}s, correct", flush=True)
    for name in datasets:
        _, inventory = oracle(dataset_root / name)
        if inventory != manifest["datasets"][name]["inventory"]:
            raise RuntimeError(f"Dataset changed during benchmark: {name}; no summary produced")
    metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(output / "metadata.json", metadata)
    write_csv(output / "summary.csv", summaries)
    print(f"Saved raw.csv, summary.csv, metadata.json and per-run JSON at {output}")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generator = commands.add_parser("generate", help="create D1-D8 datasets in a new directory")
    add_generator_arguments(generator)
    generator.set_defaults(function=generate)
    bench = commands.add_parser("benchmark", help="validate then run configurations sequentially")
    bench.add_argument("--exe", type=Path, required=True)
    bench.add_argument("--root", type=Path, required=True)
    bench.add_argument("--output", type=Path, required=True, help="new result directory")
    bench.add_argument("--build-dir", type=Path)
    bench.add_argument("--threads", type=positive, nargs="+", default=[1, 2, 4, 8])
    bench.add_argument("--repeats", type=positive, default=7)
    bench.add_argument("--datasets", nargs="+")
    bench.add_argument("--timeout", type=positive, default=300)
    bench.add_argument("--storage-note", default="not supplied; record drive model/type before formal reporting")
    bench.set_defaults(function=benchmark)
    args = parser.parse_args()
    try:
        args.function(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"experiment: {error}\n")


if __name__ == "__main__":
    main()
