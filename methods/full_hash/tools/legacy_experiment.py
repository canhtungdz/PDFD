"""Archive: reproduce private-dataset experiments made before main f54142f.

Use experiment.py with datasets/common for current team benchmarks.
This legacy generator is retained only to reproduce the earlier reports.
"""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_contract import validate


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def capture(command):
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=15)
        return (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)


class Dataset:
    def __init__(self, root, seed):
        self.root = root
        self.root.mkdir(parents=True)
        self.seed = seed
        self.rng = random.Random(seed)
        self.buckets = defaultdict(list)
        self.entries = []

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        self.entries.append({"file": name, "size": len(content), "sha256": digest})
        self.buckets[(len(content), digest)].append(name)

    def generated_group(self, tag, size, count):
        content = self.rng.randbytes(size)
        for copy in range(count):
            self.put(f"group_{tag:04d}/copy_{copy:02d}.bin", content)

    def truth(self):
        return sorted(
            [{"size_bytes": key[0], "files": sorted(names)}
             for key, names in self.buckets.items() if len(names) > 1],
            key=lambda group: group["files"][0],
        )

    def manifest(self):
        # The file list/digests also allow rechecking that source files were unchanged.
        return {"seed": self.seed, "files": self.entries, "duplicate_groups": self.truth(),
                "file_count": len(self.entries),
                "total_bytes": sum(entry["size"] for entry in self.entries),
                "redundant_copy_fraction": (
                    sum(len(names) - 1 for names in self.buckets.values()) / len(self.entries)
                    if self.entries else 0)}


def make_datasets(root, metadata, seed):
    datasets = {}
    for index, name in enumerate(("d1_small", "d2_large", "d3_mixed",
                                  "d4_dup00", "d4_dup20", "d4_dup50", "d4_dup80",
                                  "d5_same_size_unique", "d6_same_edges", "d7_edges", "d8_links")):
        ds = Dataset(root / name, seed + index)
        if name == "d1_small":
            for tag in range(192):
                ds.generated_group(tag, 4096, 2 if tag < 64 else 1)  # 256 files
        elif name == "d2_large":
            for tag in range(8):
                ds.generated_group(tag, 8 * 1024 * 1024, 2 if tag < 4 else 1)
        elif name == "d3_mixed":
            for tag in range(48):
                ds.generated_group(tag, (1024, 8192, 65536, 1048576)[tag % 4], 2 if tag < 16 else 1)
        elif name.startswith("d4_"):
            duplicates = int(name[-2:])
            # 100 paths: one representative plus copies, other files distinct.
            ds.generated_group(0, 65536, duplicates + 1)
            for tag in range(1, 100 - duplicates):
                ds.generated_group(tag, 65536, 1)
        elif name == "d5_same_size_unique":
            for tag in range(64):
                ds.generated_group(tag, 65536, 1)
        elif name == "d6_same_edges":
            for tag in range(24):
                content = b"A" * 65536 + ds.rng.randbytes(65536) + b"Z" * 65536
                ds.put(f"middle_{tag:02d}.bin", content)
                if tag < 4:
                    ds.put(f"copies/middle_{tag:02d}.bin", content)
        elif name == "d7_edges":
            for tag, data in enumerate((b"", b"x", b"y", b"\x00" * 262145)):
                ds.put(f"nested/Tiếng Việt/{tag}.bin", data)
                ds.put(f".hidden/{tag}.bin", data)
            ds.put("unique.bin", b"unique")
        else:
            ds.put("original.bin", b"hardlink dataset")
            ds.put("copy.bin", b"hardlink dataset")
            source = ds.root / "original.bin"
            os.link(source, ds.root / "hard.bin")
            ds.entries.append(dict(ds.entries[0], file="hard.bin"))
            ds.buckets[(source.stat().st_size, ds.entries[0]["sha256"])].append("hard.bin")
            (ds.root / "symbolic.bin").symlink_to("original.bin")
            (ds.root / "cycle").symlink_to(".", target_is_directory=True)
        manifest = ds.manifest()
        save_json(metadata / f"{name}.json", manifest)
        datasets[name] = ds, manifest
    return datasets


def run(exe, ds, expected, threads, schedule, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    before = time.perf_counter()
    p = subprocess.run([str(exe), "--input", str(ds.root), "--threads", str(threads),
                        "--output", str(output), "--schedule", schedule],
                       capture_output=True, text=True, timeout=120)
    duration = time.perf_counter() - before
    if p.returncode:
        raise RuntimeError(p.stderr)
    payload = json.loads(output.read_text(encoding="utf-8"))
    validate(payload, ds.root, expected, threads)
    if payload["metrics"]["threads_actual"] != threads:
        raise RuntimeError("Runtime did not supply requested threads; benchmark comparison invalid")
    return duration, payload["metrics"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path,
                        help="New, empty/nonexistent directory; default is a retained /tmp directory")
    parser.add_argument("--seed", type=int, default=20261030)
    parser.add_argument("--runs", type=int, default=7)
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8])
    args = parser.parse_args()
    if args.runs < 5 or 1 not in args.threads or any(p < 1 for p in args.threads):
        parser.error("Use at least 5 runs, positive thread counts and a 1-thread baseline")
    args.exe = args.exe.resolve(strict=True)
    args.output = args.output.resolve()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("Output directory must be new or empty to preserve earlier experiments")
    root = (args.dataset_root.resolve() if args.dataset_root
            else Path(tempfile.mkdtemp(prefix="pdfd-full-hash-data-")))
    if args.dataset_root and root.exists() and any(root.iterdir()):
        parser.error("Dataset directory must be new or empty")
    if root == args.output or root in args.output.parents or args.output in root.parents:
        parser.error("Dataset root and results must not contain one another")
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_dir = args.output / "manifests"
    datasets = make_datasets(root, manifest_dir, args.seed)
    env = {
        "created_utc": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
        "python": sys.version, "cpu": capture(["lscpu"]), "cmake": capture(["cmake", "--version"]),
        "compiler": capture(["c++", "--version"]), "openssl": capture(["openssl", "version"]),
        "dataset_root": str(root), "dataset_filesystem": capture(["df", "-T", str(root)]),
        "executable": str(args.exe), "executable_sha256": hashlib.sha256(args.exe.read_bytes()).hexdigest(),
        "build": "Release (caller must build this configuration)",
        "cache": "one warm-up per dataset/schedule/thread configuration; no cache dropping",
        "runs": args.runs, "seed": args.seed, "requested_threads": args.threads,
        "timing": "perf_counter around subprocess.run, includes startup, scanning and output completion",
        "omp_environment": {k: v for k, v in os.environ.items() if k.startswith(("OMP_", "GOMP_"))},
    }
    save_json(args.output / "environment.json", env)
    raw = []
    for name, (ds, manifest) in datasets.items():
        expected = manifest["duplicate_groups"]
        for schedule in ("static", "dynamic"):
            for threads in args.threads:
                directory = args.output / name / schedule
                run(args.exe, ds, expected, threads, schedule, directory / f"threads_{threads}_warmup.json")
                for number in range(1, args.runs + 1):
                    seconds, metrics = run(args.exe, ds, expected, threads, schedule,
                                           directory / f"threads_{threads}_run_{number:02d}.json")
                    raw.append({"dataset": name, "schedule": schedule, "threads": threads,
                                "run": number, "total_s": seconds, "correct": True, **metrics})
                print(f"PASS {name} {schedule} threads={threads}", flush=True)
        for entry in manifest["files"]:
            actual = hashlib.sha256((ds.root / entry["file"]).read_bytes()).hexdigest()
            if actual != entry["sha256"]:
                raise RuntimeError("Source changed: " + entry["file"])
    with (args.output / "raw.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(raw[0]))
        writer.writeheader()
        writer.writerows(raw)
    grouped = defaultdict(list)
    for row in raw:
        grouped[(row["dataset"], row["schedule"], row["threads"])].append(row)
    summary = []
    for (name, schedule, threads), rows in grouped.items():
        times = [row["total_s"] for row in rows]
        baseline = statistics.median(row["total_s"] for row in grouped[(name, schedule, 1)])
        median = statistics.median(times)
        summary.append({
            "dataset": name, "schedule": schedule, "threads": threads,
            "runs": len(rows), "median_total_s": median, "min_s": min(times), "max_s": max(times),
            "stdev_s": statistics.stdev(times), "speedup": baseline / median,
            "efficiency_percent": baseline / median / threads * 100,
            "median_hash_ms": statistics.median(row["hash_ms"] for row in rows),
            "correct": True,
        })
    with (args.output / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    print(f"Complete: {len(raw)} measured runs, all correct. Data retained at {root}", flush=True)


if __name__ == "__main__":
    main()
