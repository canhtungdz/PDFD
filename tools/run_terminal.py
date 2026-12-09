"""Print median wall times and optionally replace a single latest-results file."""
import sys
sys.dont_write_bytecode = True
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
import time

from test_correctness import validate

REPO = Path(__file__).resolve().parents[1]
METHODS = {"byte_compare": "dedup_byte", "full_hash": "dedup_full",
           "multi_stage": "dedup_multi", "chunk_based": "dedup_chunk"}


def save_results(path, results):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=f".{path.name}.", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({"configurations": results}, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run(args):
    source = (args.root or args.input).resolve(strict=True)
    if not source.is_dir():
        raise ValueError("Input must be an existing directory")
    datasets = sorted(p for p in source.iterdir() if p.is_dir() and not p.is_symlink()) if args.root else [source]
    if not datasets or min(args.threads) < 1 or args.repeats < 1:
        raise ValueError("Need datasets, positive threads and positive repeats")
    output = None
    if args.save_latest is not None:
        if args.save_latest.is_symlink():
            raise ValueError("--save-latest must not be a symlink")
        output = args.save_latest.resolve()
        if output.is_relative_to(source):
            raise ValueError("--save-latest must be outside the input directory")
    manifest = (source if args.root else source.parent) / "manifest.json"
    references = json.loads(manifest.read_text(encoding="utf-8"))["datasets"] if manifest.is_file() else {}
    exes = [(m, args.build_dir / "methods" / m / e) for m, e in METHODS.items()]
    if args.hybrid:
        exes.append(("chunk_hybrid", args.build_dir / "methods/chunk_based/dedup_chunk_hybrid"))
    for _, exe in exes:
        if not exe.is_file():
            raise ValueError(f"Missing executable: {exe}; build first")
    timed_out = False
    results = []
    for dataset in datasets:
        reference = references.get(dataset.name)
        for method, exe in exes:
            for threads in args.threads:
                label = f"{method}/{dataset.name}/{threads}"
                command = [str(exe.resolve()), "--input", str(dataset),
                           "--threads", str(threads), "--output", "-"]
                samples = []
                warmups = 1 if args.repeats > 1 else 0
                for repeat in range(warmups + args.repeats):
                    start = time.perf_counter()
                    try:
                        proc = subprocess.run(command, capture_output=True, text=True,
                                              encoding="utf-8", timeout=args.timeout or None)
                    except subprocess.TimeoutExpired:
                        print(f"{label}: timeout ({args.timeout}s)", flush=True)
                        timed_out = True
                        break
                    seconds = time.perf_counter() - start
                    if proc.returncode:
                        raise RuntimeError(f"{method}/{dataset.name}: {proc.stderr.strip()}")
                    data = json.loads(proc.stdout)
                    expected_method = "chunk_based" if method == "chunk_hybrid" else method
                    expected_groups = reference["duplicate_groups"] if reference is not None else data["duplicate_groups"]
                    try:
                        validate(data, expected_method, threads, expected_groups)
                    except ValueError as error:
                        raise ValueError(f"{label}: {error}") from error
                    if repeat >= warmups:
                        samples.append(seconds)
                else:
                    status = "correct" if reference is not None else "ok"
                    duration = median(samples)
                    print(f"{label}: {duration:.6f}s {status}", flush=True)
                    if output is not None:
                        results.append({
                            "configuration": label,
                            "input": str(dataset),
                            "median_seconds": duration,
                            "measured_runs": len(samples),
                            "warmup_runs": warmups,
                            "status": status,
                            "last_measured_result": data,
                        })
    if output is not None and not timed_out:
        save_results(output, results)
    return 1 if timed_out else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path, help="Run each dataset directory under this existing root")
    source.add_argument("--input", type=Path, help="Run one existing directory")
    parser.add_argument("--build-dir", type=Path, default=REPO / "build-all")
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--repeats", type=int, default=7,
                        help="Measured runs per configuration (default: 7); one warmup if greater than 1")
    parser.add_argument("--timeout", type=int, default=300,
                        help="Seconds per run; 0 waits without a time limit (default: 300)")
    parser.add_argument("--save-latest", type=Path, metavar="JSON",
                        help="Replace this file after all configurations succeed")
    parser.add_argument("--hybrid", action="store_true")
    try:
        args = parser.parse_args()
        if args.timeout < 0:
            parser.error("--timeout must be zero or positive")
        sys.exit(run(args))
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")
