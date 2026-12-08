"""Regression tests for the shared-dataset full_hash benchmark runner."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))
from generate_dataset import generate

EXE = None
BUILD = None


class SharedExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="full-hash-shared-test-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cls.root = cls.base / "common"
        with redirect_stdout(StringIO()):
            generate(argparse.Namespace(root=cls.root, seed=20261030, small_files=8, large_mib=1))
        cls.manifest = (cls.root / "manifest.json").read_bytes()

    def command(self, output):
        return [sys.executable, str(REPO / "methods/full_hash/tools/experiment.py"),
                "--exe", str(EXE), "--build-dir", str(BUILD), "--root", str(self.root),
                "--output", str(output), "--datasets", "d7_edges",
                "--threads", "1", "--schedules", "dynamic", "--runs", "5"]

    def call(self, command, success):
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_shared_manifest_and_completed_summary(self):
        output = self.base / "successful"
        self.call(self.command(output), True)
        saved = json.loads((output / "manifest.json").read_text())
        self.assertEqual(saved, json.loads(self.manifest))
        expected = saved["datasets"]["d7_edges"]["duplicate_groups"]
        files = list(output.glob("d7_edges/dynamic/threads_*.json"))
        self.assertEqual(len(files), 6)  # one warm-up plus five measured runs
        for file in files:
            self.assertEqual(json.loads(file.read_text())["duplicate_groups"], expected)
        self.assertTrue((output / "summary.csv").is_file())
        metadata = json.loads((output / "environment.json").read_text())
        self.assertTrue(metadata["dataset_verified_after"])
        self.assertEqual(metadata["seed"], 20261030)
        self.assertEqual((self.root / "manifest.json").read_bytes(), self.manifest)
        # A completed result directory cannot be overwritten by a rerun.
        before = (output / "summary.csv").read_bytes()
        self.call(self.command(output), False)
        self.assertEqual((output / "summary.csv").read_bytes(), before)

    def test_tampered_shared_data_is_rejected_before_output(self):
        file = self.root / "d7_edges/single"
        original = file.read_bytes()
        try:
            file.write_bytes(b"damaged")
            output = self.base / "must-not-exist"
            self.call(self.command(output), False)
            self.assertFalse(output.exists())
        finally:
            file.write_bytes(original)

    def test_invalid_configuration_and_debug_build(self):
        output = self.base / "invalid"
        for suffix in (["--runs", "4"], ["--threads", "2"], ["--datasets", "unknown"]):
            self.call(self.command(output) + suffix, False)
            self.assertFalse(output.exists())
        fake = self.base / "debug-build"
        fake.mkdir()
        (fake / "CMakeCache.txt").write_text("CMAKE_BUILD_TYPE:STRING=Debug\n")
        self.call(self.command(output) + ["--build-dir", str(fake)], False)
        self.assertFalse(output.exists())
        self.call(self.command(self.root / "results"), False)
        self.assertFalse((self.root / "results").exists())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    args, remaining = parser.parse_known_args()
    EXE = args.exe.resolve()
    BUILD = args.build_dir.resolve()
    unittest.main(argv=[__file__, *remaining], verbosity=2)
