"""Validate the experimental hybrid on all shared datasets and three chunk sizes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from generate_dataset import generate, verify
from test_correctness import validate


def run(args):
    exe = args.exe.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="pdfd-hybrid-test-", dir="/tmp") as folder:
        base = Path(folder)
        root = base / "common"
        generate(argparse.Namespace(root=root, seed=20261030, small_files=1000, large_mib=8))
        manifest = verify(root)
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("test_correctness.py")),
                               "--exe", f"chunk_based={exe}", "--common", str(root)],
                              capture_output=True, text=True, timeout=600)
        (out / "contract.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
        if proc.returncode:
            raise RuntimeError("Hybrid contract failed; see contract.log")
        configurations = 0
        for name, reference in manifest["datasets"].items():
            for chunk in (262144, 1048576, 4194304):
                for threads in (1, 2, 4, 8):
                    target = out / f"{name}_k{chunk}_t{threads}.json"
                    proc = subprocess.run([str(exe), "--input", str(root / name), "--output", str(target),
                                           "--threads", str(threads), "--chunk-size", str(chunk)],
                                          capture_output=True, text=True, timeout=300)
                    if proc.returncode:
                        raise RuntimeError(proc.stderr)
                    data = json.loads(target.read_text(encoding="utf-8"))
                    validate(data, "chunk_based", threads, reference["duplicate_groups"])
                    if data.get("variant") != "hybrid":
                        raise ValueError("Expected variant=hybrid")
                    configurations += 1
        verify(root)
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out / "completed.json").write_text(json.dumps({"status": "passed", "chunk_thread_dataset_configurations": configurations,
                                                       "contract": "passed", "all_correct": True}) + "\n", encoding="utf-8")
        print(f"PASS: shared contract and {configurations} hybrid chunk/thread/dataset configurations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    try:
        run(parser.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")
