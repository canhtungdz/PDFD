"""Interleaved before/after benchmarks and optional parameter sweeps (Linux/WSL)."""
import argparse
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
import tempfile
import time

from benchmark import csv_write, write_json
from generate_dataset import generate, verify
from test_correctness import validate

REPO = Path(__file__).resolve().parents[1]
METHODS = {"byte_compare": "dedup_byte", "full_hash": "dedup_full",
           "multi_stage": "dedup_multi", "chunk_based": "dedup_chunk"}


def experiment(args, root):
    if args.repeats < 5 or not args.threads or min(args.threads) < 1 or 1 not in args.threads:
        raise ValueError("Require >=5 repeats and positive thread counts including 1")
    root = root.resolve()
    out = args.output.resolve()
    if out == root or root in out.parents:
        raise ValueError("Output must be outside dataset")
    if not (root / "manifest.json").exists():
        generate(argparse.Namespace(root=root, seed=args.seed, small_files=args.small_files, large_mib=args.large_mib))
    manifest = verify(root)
    names = args.datasets or sorted(manifest["datasets"])
    if len(set(names)) != len(names) or any(n not in manifest["datasets"] for n in names):
        raise ValueError("Invalid dataset selection")
    builds = {"baseline": args.baseline_build.resolve(strict=True), "optimized": args.build_dir.resolve(strict=True)}
    caches = {}
    binaries = {}
    for version, build in builds.items():
        caches[version] = (build / "CMakeCache.txt").read_text()
        if "CMAKE_BUILD_TYPE:STRING=Release" not in caches[version]:
            raise ValueError("Both builds must use Release")
        binaries[version] = {}
        for method, name in METHODS.items():
            path = build / "methods" / method / name
            binaries[version][method] = {"path": str(path.resolve(strict=True)),
                                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    if all(binaries["baseline"][m]["sha256"] == binaries["optimized"][m]["sha256"] for m in METHODS):
        raise ValueError("Baseline and optimized executables are identical")
    if args.hybrid_exe:
        hybrid = args.hybrid_exe.resolve(strict=True)
        binaries["hybrid"] = {"chunk_based": {"path": str(hybrid), "sha256": hashlib.sha256(hybrid.read_bytes()).hexdigest()}}
    out.mkdir(parents=True, exist_ok=False)
    def capture(command):
        return subprocess.check_output(command, text=True, cwd=REPO)
    patch = subprocess.check_output(["git", "diff", "--binary", "HEAD"], cwd=REPO)
    (out / "source.patch").write_bytes(patch)
    source_paths = capture(["git", "ls-files", "--cached", "--others", "--exclude-standard", "methods", "tools", "CMakeLists.txt"])
    source_hashes = {name: hashlib.sha256((REPO / name).read_bytes()).hexdigest()
                     for name in source_paths.splitlines() if (REPO / name).is_file()}
    write_json(out / "source_hashes.json", source_hashes)
    (out / "experiment_script.py").write_bytes(Path(__file__).read_bytes())
    metadata = {"started_utc": datetime.now(timezone.utc).isoformat(),
                "platform": platform.platform(), "cpu_count": os.cpu_count(),
                "cpu": capture(["lscpu"]), "compiler": capture(["c++", "--version"]),
                "openssl": capture(["openssl", "version"]),
                "filesystems": capture(["df", "-T", str(root), *map(str, builds.values()), str(out)]),
                "head": capture(["git", "rev-parse", "HEAD"]).strip(),
                "git_status": capture(["git", "status", "--short"]),
                "source_patch_sha256": hashlib.sha256(patch).hexdigest(),
                "executable_hashes": binaries, "build_caches": caches,
                "environment": {k: v for k, v in os.environ.items() if k.startswith(("OMP_", "GOMP_", "KMP_"))},
                "seed": args.seed, "threads": sorted(set(args.threads)), "repeats": args.repeats,
                "native_storage": args.native_storage,
                "archived_output": str(getattr(args, "archived_output", out)),
                "sweep": args.sweep, "datasets": names,
                "policy": "warm-cache; one warmup per scenario/configuration; seeded shuffled order within each repeat; sequential subprocesses; full wall time including startup and JSON output"}
    write_json(out / "metadata.json", metadata)
    write_json(out / "manifest.json", manifest)
    rng = random.Random(args.seed)
    raw, summary = [], []
    for method in METHODS:
        scenarios = [("baseline", "baseline", []), ("optimized", "optimized", [])]
        if args.hybrid_exe and method == "chunk_based":
            scenarios.append(("hybrid", "hybrid", []))
        if args.sweep and method == "chunk_based":
            scenarios += [(f"chunk_{size}", "optimized", ["--chunk-size", str(size)])
                          for size in (262144, 1048576, 4194304)]
        if args.sweep and method == "multi_stage":
            scenarios += [(f"sample_{size}", "optimized", ["--sample-size", str(size)])
                          for size in (4096, 16384, 65536)]
        for dataset in names:
            for threads in metadata["threads"]:
                samples = {label: [] for label, _, _ in scenarios}
                for run in range(args.repeats + 1):
                    ordered = list(scenarios)
                    rng.shuffle(ordered)
                    for order, (label, version, options) in enumerate(ordered):
                        target = out / "json" / method / dataset / f"{label}_t{threads}_r{run}.json"
                        target.parent.mkdir(parents=True, exist_ok=True)
                        command = [binaries[version][method]["path"], "--input", str(root / dataset),
                                   "--threads", str(threads), "--output", str(target), *options]
                        started = time.perf_counter()
                        proc = subprocess.run(command, capture_output=True, text=True, timeout=300)
                        seconds = time.perf_counter() - started
                        if proc.returncode:
                            raise RuntimeError(f"{label}/{method}: {proc.stderr}")
                        data = json.loads(target.read_text(encoding="utf-8"))
                        validate(data, method, threads, manifest["datasets"][dataset]["duplicate_groups"])
                        if run:
                            samples[label].append(seconds)
                            raw.append({"scenario": label, "method": method, "dataset": dataset, "threads": threads,
                                        "run": run, "order": order, "seconds": seconds, "correct": True,
                                        "metrics": json.dumps(data.get("metrics", {}), sort_keys=True),
                                        "threads_actual_top_level": data.get("threads_actual", ""),
                                        "options": json.dumps(options)})
                for label, _, _ in scenarios:
                    values = samples[label]
                    summary.append({"scenario": label, "method": method, "dataset": dataset, "threads": threads,
                                    "repeats": args.repeats, "median_seconds": statistics.median(values),
                                    "min_seconds": min(values), "max_seconds": max(values),
                                    "stdev_seconds": statistics.stdev(values), "correct": True})
                csv_write(out / "raw.csv", raw)
                csv_write(out / "summary.csv", summary)
                print(f"{method}/{dataset}/{threads}: " + ", ".join(
                    f"{label}={statistics.median(values):.6f}s" for label, values in samples.items()), flush=True)
    verify(root)
    lookup = {(r["scenario"], r["method"], r["dataset"], r["threads"]): r["median_seconds"] for r in summary}
    comparison = []
    for row in summary:
        if row["scenario"] != "optimized":
            continue
        method, dataset, threads = row["method"], row["dataset"], row["threads"]
        before = lookup["baseline", method, dataset, threads]
        after = row["median_seconds"]
        comparison.append({"method": method, "dataset": dataset, "threads": threads,
                           "baseline_seconds": before, "optimized_seconds": after,
                           "before_over_after": before / after, "time_reduction_percent": (1 - after / before) * 100,
                           "optimized_thread_speedup": lookup["optimized", method, dataset, 1] / after,
                           "correct": True})
    csv_write(out / "comparison.csv", comparison)
    lines = ["# Optimization experiment", "", f"Measured repeats: {args.repeats}; warmups: 1 per configuration/scenario.",
             "Shuffled interleaving, warm cache, full subprocess time. Ratios near 1 may be measurement noise.", "",
             "| Method | Dataset | Threads | Before (ms) | After (ms) | Before / after | After T1 / Tp |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for row in comparison:
        lines.append(f"| {row['method']} | {row['dataset']} | {row['threads']} | {row['baseline_seconds']*1000:.3f} | "
                     f"{row['optimized_seconds']*1000:.3f} | {row['before_over_after']:.3f} | {row['optimized_thread_speedup']:.3f} |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    metadata.update(finished_utc=datetime.now(timezone.utc).isoformat(), measured_samples=len(raw), configurations=len(summary))
    write_json(out / "metadata.json", metadata)
    write_json(out / "completed.json", {"status": "passed", "measured_samples": len(raw), "configurations": len(summary),
                                        "warmups": len(summary), "all_correct": True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-build", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, default=REPO / "build-all")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", type=Path, help="Existing verified dataset; otherwise generate temporary Linux datasets")
    parser.add_argument("--datasets", nargs="+")
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--seed", type=int, default=20261030)
    parser.add_argument("--small-files", type=int, default=1000)
    parser.add_argument("--large-mib", type=int, default=8)
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--hybrid-exe", type=Path, help="Also measure the separate experimental chunk hybrid executable")
    parser.add_argument("--native-storage", action="store_true",
                        help="Copy the same executables/cache to Linux temporary storage, measure there, then archive output")
    args = parser.parse_args()
    try:
        if args.small_files < 1 or args.large_mib < 1:
            raise ValueError("Dataset sizes must be positive")
        if args.root and not (args.root / "manifest.json").is_file():
            raise ValueError("--root must have an existing manifest")
        if args.root and (args.output.resolve() == args.root.resolve() or args.root.resolve() in args.output.resolve().parents):
            raise ValueError("Output archive must be outside dataset")
        if args.output.exists():
            raise ValueError("Output must be a new directory")
        with tempfile.TemporaryDirectory(prefix="pdfd-optimization-", dir="/tmp") as folder:
            temporary = Path(folder)
            root = args.root or temporary / "common"
            if args.native_storage:
                args.archived_output = args.output.resolve()
                for attribute, name in (("baseline_build", "baseline"), ("build_dir", "optimized")):
                    original = getattr(args, attribute).resolve(strict=True)
                    staged = temporary / name
                    staged.mkdir()
                    shutil.copy2(original / "CMakeCache.txt", staged / "CMakeCache.txt")
                    for method, executable in METHODS.items():
                        target = staged / "methods" / method / executable
                        target.parent.mkdir(parents=True)
                        shutil.copy2(original / "methods" / method / executable, target)
                    setattr(args, attribute, staged)
                args.output = temporary / "measurements"
                if args.hybrid_exe:
                    staged_hybrid = temporary / "dedup_chunk_hybrid"
                    shutil.copy2(args.hybrid_exe.resolve(strict=True), staged_hybrid)
                    args.hybrid_exe = staged_hybrid
            try:
                experiment(args, root)
            finally:
                if args.native_storage and args.output.exists():
                    # Preserve partial evidence too; completed.json distinguishes
                    # a successful run. Never overwrite an existing archive.
                    shutil.copytree(args.output, args.archived_output)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
