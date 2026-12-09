"""Contract v1.0 tests for any subset of the four standalone executables."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

METHODS = {"byte_compare", "full_hash", "multi_stage", "chunk_based"}
EXECUTABLES = {}
COMMON = None

def parse_exe(value):
    method, sep, path = value.partition("=")
    if not sep or method not in METHODS:
        raise argparse.ArgumentTypeError("use METHOD=/path/to/executable")
    return method, Path(path).resolve(strict=True)

def oracle(root):
    buckets = {}
    for current, _, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(current) / name
            if not path.is_symlink() and path.is_file():
                buckets.setdefault(path.read_bytes(), []).append(path.relative_to(root).as_posix())
    return sorted(({"size_bytes": len(data), "files": sorted(paths)} for data, paths in buckets.items()
                   if len(paths) > 1), key=lambda g: g["files"][0])

def validate(data, method, threads, expected):
    if (data.get("schema_version") != "1.0" or data.get("method") != method or
        type(data.get("threads")) is not int or data["threads"] != threads or
        data.get("errors") != [] or data.get("duplicate_groups") != expected):
        raise ValueError("Contract or ground truth mismatch")
    seen = set()
    for group in data["duplicate_groups"]:
        if type(group["size_bytes"]) is not int or group["size_bytes"] < 0 or len(group["files"]) < 2:
            raise ValueError("Invalid group")
        for name in group["files"]:
            if name in seen or name.startswith(("/", "./")) or ".." in Path(name).parts:
                raise ValueError("Invalid or repeated path")
            seen.add(name)

class Contract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pdfd-shared-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "input"
        self.root.mkdir()
        self.output = self.base / "out.json"

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def invoke(self, method, count=1, root=None, output=None, extra=(), environment=None, ok=True):
        target = output or self.output
        result = subprocess.run([str(EXECUTABLES[method]), "--input", str(root or self.root),
                                 "--threads", str(count), "--output", str(target), *extra],
                                text=True, capture_output=True, timeout=120, env=environment)
        if not ok:
            self.assertNotEqual(result.returncode, 0, method)
            self.assertTrue(result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(target.read_text(encoding="utf-8"))

    def test_content_boundaries_and_determinism(self):
        rng = random.Random(20261030)
        for i, size in enumerate((0, 1, 65535, 65536, 1048575, 1048576, 1048577, 8*1048576+17)):
            content = rng.randbytes(size)
            self.put(f"a/{i}", content)
            self.put(f"b/{i}", content)
            if size:
                other = bytearray(content); other[size//2] ^= 1
                self.put(f"different/{i}", other)
        for name in (".hidden", "tiếng Việt/😀", 'quote"and\\slash\nname'):
            self.put(name, b"special")
        expected = oracle(self.root)
        before = {p: hashlib.sha256(p.read_bytes()).digest() for p in self.root.rglob("*") if p.is_file()}
        for method in EXECUTABLES:
            for count in (1, 2, 4, 8):
                for repeat in range(2):
                    with self.subTest(method=method, threads=count, repeat=repeat):
                        validate(self.invoke(method,count),method,count,expected)
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).digest() for p in before})

    def test_empty_singleton(self):
        for method in EXECUTABLES:
            validate(self.invoke(method), method, 1, [])
        self.put("only", b"unique")
        for method in EXECUTABLES:
            validate(self.invoke(method), method, 1, [])

    def test_stdout_without_result_file(self):
        self.put("a", b"same")
        self.put("b", b"same")
        expected = oracle(self.root)
        before = set(self.base.rglob("*"))
        for method, exe in EXECUTABLES.items():
            proc = subprocess.run([str(exe), "--input", str(self.root), "--threads", "4", "--output", "-"],
                                  cwd=self.base, capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            validate(json.loads(proc.stdout), method, 4, expected)
            self.assertEqual(set(self.base.rglob("*")), before)

    def test_links(self):
        source=self.put("a",b"links")
        self.put("b", b"links"); os.link(source,self.root/"hard")
        (self.root/"symbolic").symlink_to("a")
        (self.root/"loop").symlink_to(".",target_is_directory=True)
        (self.root/"broken").symlink_to("missing")
        os.mkfifo(self.root/"fifo")
        for method in EXECUTABLES:
            validate(self.invoke(method,8),method,8,oracle(self.root))

    def test_invalid_cli(self):
        for method, exe in EXECUTABLES.items():
            self.assertEqual(subprocess.run([str(exe),"--help"],capture_output=True).returncode,0)
            self.assertNotEqual(subprocess.run([str(exe)],capture_output=True).returncode,0)
            for value in ("0","-1","1x","2147483648"):
                self.invoke(method,value,ok=False)
            self.invoke(method,extra=("--threads","2"),ok=False)
            self.invoke(method,extra=("--unknown","x"),ok=False)
            self.invoke(method,root=self.base/"missing",ok=False)

    def test_output_safety(self):
        source=self.put("a",b"preserve")
        symlink=self.base/"alias"; symlink.symlink_to(source)
        hard=self.base/"hard"; os.link(source,hard)
        blocker=self.base/"blocker"; blocker.write_text("x")
        for method in EXECUTABLES:
            for target in (source,self.root/"new.json",symlink,hard,blocker/"out"):
                self.invoke(method,output=target,ok=False)
            validate(self.invoke(method,output=self.base/"new"/"out"),method,1,[])
        self.assertEqual(source.read_bytes(),b"preserve")

    def test_permission_errors(self):
        if os.geteuid()==0: self.skipTest("run non-root")
        source=self.put("unreadable",b"singleton"); source.chmod(0)
        try:
            for method in EXECUTABLES: self.invoke(method,ok=False)
        finally: source.chmod(0o600)
        folder=self.root/"denied"; folder.mkdir(); folder.chmod(0)
        try:
            for method in EXECUTABLES: self.invoke(method,ok=False)
        finally: folder.chmod(0o700)

    @unittest.skipIf(sys.platform == "darwin", "macOS filesystem rejects invalid UTF-8 filenames")
    def test_invalid_utf8(self):
        self.put("copy",b"same")
        bad=os.fsencode(self.root)+b"/bad_\xff"
        with open(bad,"wb") as f: f.write(b"same")
        try:
            for method in EXECUTABLES: self.invoke(method,ok=False)
        finally: os.unlink(bad)

    def test_thread_limit(self):
        self.put("a",b"x"*2097152); self.put("b",b"x"*2097152)
        for method in EXECUTABLES:
            validate(self.invoke(method,8,environment={**os.environ,"OMP_THREAD_LIMIT":"2"}),method,8,oracle(self.root))

    def test_tuning_and_parallel_buckets(self):
        # A large single size bucket exercises intra-bucket parallelism. Many
        # independent classes exercise exact verification after hash grouping.
        for i in range(96):
            self.put(f"small/{i:03}", bytes([i % 24]) * 32768)
        self.put("large/a", b"x" * (2 * 1048576 + 1))
        self.put("large/b", b"x" * (2 * 1048576 + 1))
        expected = oracle(self.root)
        for method in EXECUTABLES:
            for count in (1, 4, 8):
                for limit in ("1", "2", "8"):
                    data = self.invoke(method, count, environment={**os.environ, "OMP_THREAD_LIMIT": limit})
                    validate(data, method, count, expected)
                    actual = data.get("threads_actual", data.get("metrics", {}).get("threads_actual_max", 1))
                    self.assertLessEqual(actual, min(count, int(limit)))
        if "multi_stage" in EXECUTABLES:
            for size in (1, 4096, 16384, 65536, 4194304):
                data = self.invoke("multi_stage", 4, extra=("--sample-size", str(size)))
                validate(data, "multi_stage", 4, expected)
                self.assertEqual(data["metrics"]["sample_size_bytes"], size)
            for value in ("0", "-1", "x", "18446744073709551616"):
                self.invoke("multi_stage", extra=("--sample-size", value), ok=False)

    def test_common_ground_truth(self):
        if COMMON is None: self.skipTest("pass --common for shared manifest")
        manifest=json.loads((COMMON/"manifest.json").read_text(encoding="utf-8"))
        for name,reference in manifest["datasets"].items():
            root=COMMON/name
            self.assertEqual(oracle(root),reference["duplicate_groups"])
            for method in EXECUTABLES:
                for count in (1,2,4,8):
                    with self.subTest(dataset=name,method=method,threads=count):
                        validate(self.invoke(method,count,root=root),method,count,reference["duplicate_groups"])

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe",type=parse_exe,action="append",required=True)
    parser.add_argument("--common",type=Path)
    args, rest=parser.parse_known_args()
    EXECUTABLES=dict(args.exe); COMMON=args.common.resolve() if args.common else None
    unittest.main(argv=[__file__,*rest],verbosity=2)
