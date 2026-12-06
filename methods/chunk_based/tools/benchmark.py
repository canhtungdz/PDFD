"""Benchmark chunk_based sequentially, checking the shared manifest before/after."""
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

METHOD = Path(__file__).resolve().parents[1]
REPO = METHOD.parents[1]
sys.path.insert(0, str(REPO / "tools"))
from generate_dataset import oracle
sys.path.insert(0, str(METHOD / "tests"))
from test_correctness import validate

def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def command_output(command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

def cache_info(directory):
    values = {}
    for line in (directory / "CMakeCache.txt").read_text().splitlines():
        if line.startswith(("//", "#")) or "=" not in line or ":" not in line.split("=", 1)[0]:
            continue
        key, value = line.split("=", 1)
        values[key.split(":", 1)[0]] = value
    if values.get("CMAKE_BUILD_TYPE") != "Release":
        raise ValueError("Benchmark requires a Release build")
    return {key: value for key, value in values.items() if key.startswith(("CMAKE_CXX_", "OpenMP_", "OPENSSL_"))
            or key == "CMAKE_BUILD_TYPE"}

def benchmark(args):
    if args.repeats < 5 or 1 not in args.threads or min(args.threads) < 1 or args.chunk_size < 1 or args.timeout < 1:
        raise ValueError("Require >=5 repeats, positive threads including 1, positive chunk size")
    exe = args.exe.resolve(strict=True)
    root = args.root.resolve(strict=True)
    output = args.output.resolve()
    if root == output or root in output.parents:
        raise ValueError("Benchmark output must be outside the dataset root")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    names = args.datasets or sorted(manifest["datasets"])
    if not names or len(set(names)) != len(names) or any(
        name not in manifest["datasets"] or Path(name).name != name or name in (".", "..") for name in names
    ):
        raise ValueError("Select distinct dataset names from the manifest")
    build = cache_info(args.build_dir or exe.parent)
    def check_inputs():
        for name in names:
            groups, inventory = oracle(root / name)
            reference = manifest["datasets"][name]
            if groups != reference["duplicate_groups"] or inventory != reference["inventory"]:
                raise ValueError(f"Dataset differs from manifest: {name}")
    check_inputs()
    output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "started_utc": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
        "cpu_logical_count": os.cpu_count(), "cpu_info": command_output(["lscpu"]),
        "storage_note": args.storage_note, "filesystem": command_output(["df", "-T", str(root)]),
        "compiler": command_output([build["CMAKE_CXX_COMPILER"], "--version"]), "cmake": build,
        "openssl": command_output(["openssl", "version"]), "python": sys.version,
        "executable": str(exe), "executable_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
        "dataset_root": str(root), "manifest_sha256": hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest(),
        "seed": manifest["seed"], "generator": manifest["generator"], "datasets": names,
        "dataset_summary": {name: {key: manifest["datasets"][name][key] for key in ("files", "total_bytes")}
                            for name in names},
        "threads": sorted(set(args.threads)), "chunk_size": args.chunk_size, "repeats": args.repeats,
        "warmups_per_configuration": 1, "cache_policy": "warm-cache",
        "timer": "perf_counter around subprocess.run, includes startup and completed JSON output",
        "openmp_environment": {k: v for k, v in os.environ.items() if k.startswith(("OMP_", "GOMP_", "KMP_"))},
        "peak_rss_note": "Linux /proc/self/status VmHWM immediately before JSON serialization, KiB; null if unavailable",
    }
    # Retain ground truth alongside results even if the temporary dataset is removed.
    write_json(output / "manifest.json", manifest)
    write_json(output / "metadata.json", metadata)
    raw, summary = [], []
    for name in names:
        target = output / name
        target.mkdir()
        expected = manifest["datasets"][name]["duplicate_groups"]
        baseline = None
        for count in metadata["threads"]:
            samples = []
            for run in range(args.repeats + 1):
                result_path = target / f"threads_{count}_{'warmup' if run == 0 else f'run_{run:02}'}.json"
                command = [str(exe), "--input", str(root / name), "--threads", str(count),
                           "--output", str(result_path), "--chunk-size", str(args.chunk_size)]
                started = time.perf_counter()
                completed = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout)
                seconds = time.perf_counter() - started
                if completed.returncode:
                    raise RuntimeError(completed.stderr)
                result = json.loads(result_path.read_text(encoding="utf-8"))
                validate(result, expected, count)
                if run:
                    samples.append(seconds)
                    raw.append({"dataset": name, "threads": count, "run": run, "seconds": seconds,
                                "correct": True, **result["metrics"]})
            median = statistics.median(samples)
            if count == 1:
                baseline = median
            reference = manifest["datasets"][name]
            summary.append({"dataset": name, "threads": count, "files": reference["files"],
                            "total_bytes": reference["total_bytes"], "repeats": args.repeats,
                            "median_seconds": median, "min_seconds": min(samples), "max_seconds": max(samples),
                            "stdev_seconds": statistics.stdev(samples), "speedup": baseline / median,
                            "efficiency_percent": baseline / median / count * 100, "correct": True})
            write_csv(output / "raw.csv", raw)
            print(f"{name}, threads={count}: median={median:.6f}s, correct", flush=True)
    check_inputs()
    metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(output / "metadata.json", metadata)
    write_csv(output / "summary.csv", summary)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new result directory")
    parser.add_argument("--build-dir", type=Path)
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--chunk-size", type=int, default=1048576)
    parser.add_argument("--datasets", nargs="+")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--storage-note", default="Drive model not recorded; not a formal cross-method comparison")
    try:
        benchmark(parser.parse_args())
    except (OSError, ValueError, KeyError, AssertionError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"benchmark: {error}\n")
