"""Build and validate chunk_based in one Linux session; optionally benchmark."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[3]
METHOD = REPO / "methods" / "chunk_based"

def run_validation(args, common):
    output = args.output.resolve()
    common = common.resolve()
    if output == common or common in output.parents:
        raise ValueError("Validation output must be outside the dataset root")
    output.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(name, command, environment=None):
        print(f"[{name}] {' '.join(map(str, command))}", flush=True)
        completed = subprocess.run(list(map(str, command)), cwd=REPO, env=environment,
                                   capture_output=True, text=True, timeout=600)
        log = completed.stdout + completed.stderr
        (output / f"{name}.log").write_text(log, encoding="utf-8")
        print(log, end="", flush=True)
        commands.append({"name": name, "command": list(map(str, command)), "exit_code": completed.returncode})
        if completed.returncode:
            raise RuntimeError(f"{name} failed; see {output / (name + '.log')}")

    if not (common / "manifest.json").is_file():
        run("generate-dataset", [sys.executable, "tools/generate_dataset.py", "--root", common, "--seed", "20261030"])
    run("verify-dataset", [sys.executable, "tools/generate_dataset.py", "--root", common, "--verify"])
    shutil.copyfile(common / "manifest.json", output / "manifest.json")
    build = METHOD / "build"
    run("configure-release", ["cmake", "-S", METHOD, "-B", build, "-DCMAKE_BUILD_TYPE=Release"])
    run("build-release", ["cmake", "--build", build, "-j", "4"])
    run("ctest-release", ["ctest", "--test-dir", build, "--output-on-failure"])
    run("correctness", [sys.executable, METHOD / "tests/test_correctness.py", "--exe", build / "dedup_chunk",
                        "--probe", build / "chunk_fingerprint_probe", "--common", common])
    integration = METHOD / "build-integration"
    run("configure-integration", ["cmake", "-S", REPO, "-B", integration,
                                  "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=OFF"])
    run("build-integration", ["cmake", "--build", integration, "--target", "dedup_chunk", "-j", "4"])
    run("integration-help", [integration / "methods/chunk_based/dedup_chunk", "--help"])
    if args.ubsan:
        import os
        sanitized = METHOD / "build-ubsan"
        run("configure-ubsan", ["cmake", "-S", METHOD, "-B", sanitized, "-DCMAKE_BUILD_TYPE=Debug",
                                "-DCMAKE_CXX_FLAGS=-fsanitize=undefined"])
        run("build-ubsan", ["cmake", "--build", sanitized, "-j", "4"])
        run("ctest-ubsan", ["ctest", "--test-dir", sanitized, "--output-on-failure"],
            {**os.environ, "UBSAN_OPTIONS": "halt_on_error=1"})
    if args.benchmark:
        run("benchmark", [sys.executable, METHOD / "tools/benchmark.py", "--exe", build / "dedup_chunk",
                          "--root", common, "--output", output / "benchmark", "--repeats", args.repeats,
                          "--storage-note", args.storage_note])
    record = {"completed_utc": datetime.now(timezone.utc).isoformat(), "commands": commands,
              "common_root": str(common), "temporary_dataset": args.common is None and not (REPO / "datasets/common/manifest.json").is_file(),
              "status": "passed"}
    (output / "validation.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Validation complete: {output}", flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new result directory")
    parser.add_argument("--common", type=Path, help="existing dataset root with manifest.json")
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--ubsan", action="store_true")
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--storage-note", default="Record drive model/type before formal cross-method reporting")
    args = parser.parse_args()
    try:
        if args.benchmark and args.repeats < 5:
            raise ValueError("Use at least 5 benchmark repeats")
        common = args.common or REPO / "datasets/common"
        if args.common and not (common / "manifest.json").is_file():
            raise ValueError("--common must contain an existing manifest.json")
        if (common / "manifest.json").is_file():
            run_validation(args, common)
        else:
            # Keep one WSL session alive until generation, tests and measurements finish.
            with tempfile.TemporaryDirectory(prefix="pdfd-chunk-validation-") as temporary:
                run_validation(args, Path(temporary) / "common")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"validate: {error}\n")

if __name__ == "__main__":
    main()
