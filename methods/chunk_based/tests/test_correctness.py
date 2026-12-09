"""Independent byte oracle, CLI contract, fingerprint oracle and error tests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest

EXE = None
PROBE = None
COMMON = None
MIB = 1048576

def oracle(root):
    buckets = {}
    for current, _, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(current) / name
            if path.is_symlink() or not path.is_file():
                continue
            buckets.setdefault(path.read_bytes(), []).append(path.relative_to(root).as_posix())
    return sorted(({"size_bytes": len(data), "files": sorted(paths)}
                   for data, paths in buckets.items() if len(paths) > 1), key=lambda group: group["files"][0])

def validate(result, expected, threads):
    # Keep checks enabled under python -O: benchmark correctness is mandatory.
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(result["schema_version"] == "1.0", "Invalid schema_version")
    require(result["method"] == "chunk_based", "Invalid method")
    require(type(result["threads"]) is int and result["threads"] == threads, "Invalid threads")
    require(result["errors"] == [], "Result contains errors")
    require(result["duplicate_groups"] == expected, "Duplicate groups differ from ground truth")
    seen = set()
    for group in result["duplicate_groups"]:
        require(type(group["size_bytes"]) is int and group["size_bytes"] >= 0, "Invalid group size")
        require(len(group["files"]) >= 2 and group["files"] == sorted(group["files"]), "Invalid file order or group length")
        for path in group["files"]:
            require(path not in seen and not path.startswith(("/", "./")) and ".." not in Path(path).parts, "Invalid or repeated relative path")
            seen.add(path)

class Correctness(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pdfd-chunk-test-")
        self.base = Path(self.temp.name)
        self.root = self.base / "input"
        self.root.mkdir()
        self.output = self.base / "output.json"

    def tearDown(self):
        self.temp.cleanup()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def run_dedup(self, threads=1, extra=(), root=None, output=None, success=True, environment=None):
        command = [str(EXE), "--input", str(root or self.root), "--threads", str(threads),
                   "--output", str(output or self.output), *map(str, extra)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, env=environment)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads((output or self.output).read_text(encoding="utf-8"))
        self.assertNotEqual(result.returncode, 0, command)
        self.assertTrue(result.stderr)

    def test_boundaries_threads_and_repeatability(self):
        rng = random.Random(20261030)
        for i, size in enumerate((0, 1, 65535, MIB - 1, MIB, MIB + 1, 8 * MIB + 17)):
            data = rng.randbytes(size)
            self.put(f"original/{i}", data)
            self.put(f"copy/{i}", data)
            if size:
                other = bytearray(data)
                other[len(other) // 2] ^= 1
                self.put(f"different/{i}", other)
        self.put(".hidden", b"unicode\x00payload")
        self.put("tiếng Việt/lồng/ảnh.bin", b"unicode\x00payload")
        self.put("emoji/😀.bin", b"unicode\x00payload")
        self.put('quote"slash\\and\nnewline', b"unicode\x00payload")
        self.put("unique-size", b"seven!!")
        expected = oracle(self.root)
        baseline = None
        for size in (MIB, 262144, 2 * MIB):
            for threads in (1, 2, 4, 8):
                for repeat in range(2):
                    with self.subTest(chunk_size=size, threads=threads, repeat=repeat):
                        result = self.run_dedup(threads, ("--chunk-size", size))
                        validate(result, expected, threads)
                        stable = {k: v for k, v in result.items() if k not in ("threads", "metrics")}
                        if baseline is None:
                            baseline = stable
                        self.assertEqual(stable, baseline)
                        self.assertGreaterEqual(result["metrics"]["threads_actual_max"], 1)
                        # The experimental hybrid can distribute small files
                        # across workers; only the default variant is bounded
                        # by the largest per-file chunk count.
                        bound = threads if result.get("variant") == "hybrid" else min(threads, (8 * MIB + 17 + size - 1) // size)
                        self.assertLessEqual(result["metrics"]["threads_actual_max"], bound)
                        self.assertLessEqual(result["metrics"]["verify_threads_actual"], threads)
        self.assertEqual(oracle(self.root), expected)

    def test_empty_and_singleton(self):
        validate(self.run_dedup(), [], 1)
        self.put("only", b"only")
        validate(self.run_dedup(), [], 1)

    @unittest.skipIf(sys.platform == "darwin", "macOS filesystem rejects invalid UTF-8 filenames")
    def test_invalid_utf8_filename_is_an_error(self):
        self.put("copy", b"same")
        self.output.write_bytes(b"previous output")
        for name in (b"bad_\xff", b"bad_\xc0\xaf", b"bad_\xed\xa0\x80",
                     b"bad_\xf4\x90\x80\x80", b"bad_\xe2\x82", b"bad_\x80"):
            path = os.fsencode(self.root) + b"/" + name
            with self.subTest(name=name):
                with open(path, "wb") as stream:
                    stream.write(b"same")
                try:
                    self.run_dedup(success=False)
                    self.assertEqual(self.output.read_bytes(), b"previous output")
                finally:
                    os.unlink(path)

    def test_openmp_runtime_thread_limit(self):
        self.put("a", b"x" * (4 * MIB))
        self.put("b", b"x" * (4 * MIB))
        result = self.run_dedup(threads=8, environment={**os.environ, "OMP_THREAD_LIMIT": "2"})
        validate(result, oracle(self.root), 8)
        self.assertGreaterEqual(result["metrics"]["threads_actual_max"], 1)
        self.assertLessEqual(result["metrics"]["threads_actual_max"], 2)

    def test_validation_remains_enabled_with_python_optimization(self):
        program = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from test_correctness import validate; "
            "validate(dict(schema_version='1.0', method='incorrect', threads=1, "
            "duplicate_groups=[], errors=[]), [], 1)"
        )
        result = subprocess.run([sys.executable, "-O", "-c", program, str(Path(__file__).parent)],
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid method", result.stderr)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux VmHWM measurement")
    def test_rss_excludes_python_parent_memory(self):
        padding = bytearray(64 * MIB)
        result = self.run_dedup()
        rss = result["metrics"]["peak_rss_kib_before_output"]
        self.assertIsNotNone(rss)
        self.assertGreater(rss, 0)
        self.assertLess(rss, len(padding) // 1024, "RSS appears to include the Python parent's allocated memory")

    def test_links(self):
        original = self.put("original", b"hardlink bytes")
        self.put("copy", b"hardlink bytes")
        os.link(original, self.root / "hardlink")
        (self.root / "symlink").symlink_to("original")
        (self.root / "loop").symlink_to(".", target_is_directory=True)
        (self.root / "dangling").symlink_to("missing")
        os.mkfifo(self.root / "fifo")
        for threads in (1, 2, 4, 8):
            validate(self.run_dedup(threads), oracle(self.root), threads)

    def test_fingerprint_against_python(self):
        if PROBE is None:
            self.skipTest("pass --probe for independent fingerprint checks")
        rng = random.Random(19)
        for size, width in ((0, MIB), (1, MIB), (MIB, MIB), (MIB + 1, MIB),
                            (8 * MIB + 31, MIB), (133, 17), (32, 1), (3, 2**64 - 1)):
            data = rng.randbytes(size)
            file = self.put("probe", data)
            chunks = [hashlib.sha256(data[i:i + width]).digest() for i in range(0, size, width)]
            expected = hashlib.sha256(b"PDFD:chunk_based:v1" + struct.pack(">QQQ", size, width, len(chunks)) + b"".join(chunks)).hexdigest()
            for threads in (1, 2, 4, 8):
                with self.subTest(size=size, width=width, threads=threads):
                    result = subprocess.run([str(PROBE), str(file), str(threads), str(width)],
                                            capture_output=True, text=True, check=True, timeout=60)
                    self.assertEqual(result.stdout.strip(), expected)

    def test_invalid_cli(self):
        self.assertEqual(subprocess.run([str(EXE), "--help"], capture_output=True).returncode, 0)
        for args in ([], ["--input"], ["--unknown", "x"]):
            result = subprocess.run([str(EXE), *args], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        for value in ("0", "-1", "+1", "1x", "1.5", "2147483648", "18446744073709551616"):
            self.run_dedup(threads=value, success=False)
        for value in ("0", "-1", "1x", "18446744073709551616"):
            self.run_dedup(extra=("--chunk-size", value), success=False)
        self.run_dedup(extra=("--threads", "2"), success=False)
        self.run_dedup(root=self.base / "absent", success=False)
        self.run_dedup(root=self.put("not-dir", b"x"), success=False)

    def test_output_safety_and_write_errors(self):
        source = self.put("source", b"never overwrite")
        self.run_dedup(output=source, success=False)
        self.run_dedup(output=self.root / "new.json", success=False)
        link = self.base / "alias.json"
        link.symlink_to(source)
        self.run_dedup(output=link, success=False)
        hard = self.base / "hard.json"
        os.link(source, hard)
        self.run_dedup(output=hard, success=False)
        directory_alias = self.base / "dir-alias"
        directory_alias.symlink_to(self.root, target_is_directory=True)
        self.run_dedup(output=directory_alias / "new.json", success=False)
        self.run_dedup(output=self.base, success=False)
        blocker = self.base / "blocker"
        blocker.write_text("block")
        self.run_dedup(output=blocker / "result.json", success=False)
        self.assertEqual(source.read_bytes(), b"never overwrite")
        validate(self.run_dedup(output=self.base / "new" / "result.json"), [], 1)

    def test_unreadable_file_and_directory(self):
        if os.geteuid() == 0:
            self.skipTest("Run as non-root for permission errors")
        file = self.put("unreadable-singleton", b"unreadable")
        file.chmod(0)
        try:
            for count in (1, 8):
                self.run_dedup(threads=count, success=False)
        finally:
            file.chmod(0o600)
        folder = self.root / "denied"
        folder.mkdir()
        folder.chmod(0)
        try:
            self.run_dedup(success=False)
        finally:
            folder.chmod(0o700)

    def test_common_manifest(self):
        if COMMON is None:
            self.skipTest("pass --common to test generated shared datasets")
        manifest = json.loads((COMMON / "manifest.json").read_text(encoding="utf-8"))
        for name, reference in manifest["datasets"].items():
            root = COMMON / name
            self.assertEqual(oracle(root), reference["duplicate_groups"])
            for count in (1, 2, 4, 8):
                with self.subTest(dataset=name, threads=count):
                    validate(self.run_dedup(count, root=root), reference["duplicate_groups"], count)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--probe", type=Path)
    parser.add_argument("--common", type=Path)
    args, remaining = parser.parse_known_args()
    EXE = args.exe.resolve()
    PROBE = args.probe.resolve() if args.probe else None
    COMMON = args.common.resolve() if args.common else None
    unittest.main(argv=[__file__, *remaining], verbosity=2)
