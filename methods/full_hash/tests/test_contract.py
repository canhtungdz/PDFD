"""Independent byte oracle and CLI/JSON integration tests for full_hash."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

EXE = None


def oracle(root):
    """Small-fixture oracle: compare full bytes, without consulting detector hashes."""
    buckets = defaultdict(list)
    for path in root.rglob("*"):
        if not path.is_symlink() and path.is_file():
            buckets[path.read_bytes()].append(path.relative_to(root).as_posix())
    return sorted(
        [{"size_bytes": len(data), "files": sorted(names)}
         for data, names in buckets.items() if len(names) > 1],
        key=lambda group: group["files"][0],
    )


def validate(payload, root, expected, threads):
    assert payload["schema_version"] == "1.0"
    assert payload["method"] == "full_hash"
    assert type(payload["threads"]) is int and payload["threads"] == threads
    assert payload["errors"] == []
    groups = payload["duplicate_groups"]
    seen = set()
    for group in groups:
        assert type(group["size_bytes"]) is int and group["size_bytes"] >= 0
        names = group["files"]
        assert len(names) >= 2 and names == sorted(names)
        assert len(set(names)) == len(names)
        for name in names:
            assert not name.startswith(("/", "./")) and ".." not in Path(name).parts
            # Backslash can be a literal filename character on POSIX.
            assert name not in seen
            seen.add(name)
            path = root / name
            assert not path.is_symlink() and path.is_file()
            assert path.stat().st_size == group["size_bytes"]
    assert groups == sorted(groups, key=lambda group: group["files"][0])
    assert groups == expected, (groups, expected)


class Contract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="full-hash-contract-")
        self.base = Path(self.temp.name)
        self.root = self.base / "input"
        self.root.mkdir()
        self.output = self.base / "results" / "result.json"

    def tearDown(self):
        self.temp.cleanup()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def run_exe(self, args, success=True, env=None):
        completed = subprocess.run([str(EXE), *map(str, args)], capture_output=True,
                                   text=True, errors="backslashreplace", timeout=45, env=env)
        if success:
            self.assertEqual(completed.returncode, 0, completed.stderr)
        else:
            self.assertNotEqual(completed.returncode, 0)
            self.assertTrue(completed.stderr.strip())
        return completed

    def command(self, threads=1, schedule="dynamic", output=None):
        return ["--input", self.root, "--threads", threads, "--output", output or self.output,
                "--schedule", schedule]

    def test_matrix_and_source_integrity(self):
        self.put("a.bin", bytes(range(256)) * 8)
        self.put("nested/b.bin", bytes(range(256)) * 8)
        self.put(".hidden", bytes(range(256)) * 8)
        self.put("same_size_different", b"x" * 2048)
        self.put("empty1", b"")
        self.put("nested/empty2", b"")
        self.put("one", b"x")
        self.put("two", b"y")
        self.put("unique", b"unique size")
        self.put('Tiếng Việt/ảnh "đẹp".bin', b"unicode duplicate")
        self.put("unicode_copy", b"unicode duplicate")
        if os.name == "posix":
            self.put("line\nbreak\\tab\t", b"unicode duplicate")
        edge = b"a" * 65536 + b"m" * 65536 + b"z" * 65536
        self.put("edge1", edge)
        self.put("edge2", edge[:90000] + b"!" + edge[90001:])
        rng = random.Random(42)
        for size in (262143, 262144, 262145, 524288):
            content = rng.randbytes(size)
            self.put(f"boundary/{size}_a", content)
            self.put(f"boundary/{size}_b", content)
        if os.name == "posix":
            os.link(self.root / "a.bin", self.root / "hardlink")
            (self.root / "link_file").symlink_to(self.root / "a.bin")
            (self.root / "link_dir").symlink_to(self.root, target_is_directory=True)
            (self.root / "dangling").symlink_to(self.root / "missing")
        expected = oracle(self.root)
        before = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.root.rglob("*") if p.is_file() and not p.is_symlink()}
        for schedule in ("static", "dynamic"):
            for threads in (1, 2, 4, 8):
                for repeat in range(2):
                    with self.subTest(schedule=schedule, threads=threads, repeat=repeat):
                        self.run_exe(self.command(threads, schedule))
                        payload = json.loads(self.output.read_text(encoding="utf-8"))
                        validate(payload, self.root, expected, threads)
                        m = payload["metrics"]
                        self.assertEqual(m["schedule"], schedule)
                        self.assertEqual(m["threads_actual"], threads)
                        self.assertEqual(m["files_scanned"], len(before))
        after = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.root.rglob("*") if p.is_file() and not p.is_symlink()}
        self.assertEqual(before, after)

    def test_empty_and_unique_sizes(self):
        for fixtures in ([], [("a", b"x"), ("b", b"yy")]):
            for name, data in fixtures:
                self.put(name, data)
            self.run_exe(self.command())
            payload = json.loads(self.output.read_text())
            validate(payload, self.root, [], 1)
            self.assertEqual(payload["metrics"]["files_hashed"], 0)

    def test_cli_errors(self):
        self.run_exe(["--help"])
        for threads in ("0", "-1", "1.5", "a", "2x", "+2", "999999999999999999999"):
            self.run_exe(self.command(threads), success=False)
        for args in ([], ["--input"], ["--help", "extra"], ["--unknown", "x"],
                     self.command() + ["--threads", "2"],
                     self.command(schedule="guided")):
            self.run_exe(args, success=False)
        self.run_exe(["--input", self.base / "absent", "--threads", 1,
                      "--output", self.output], success=False)
        file = self.put("a", b"a")
        self.run_exe(["--input", file, "--threads", 1, "--output", self.output], success=False)

    def test_output_safety(self):
        source = self.put("a", b"keep this content")
        self.put("b", b"keep this content")
        self.run_exe(self.command(output=source), success=False)
        self.run_exe(self.command(output=self.root / "new.json"), success=False)
        self.run_exe(self.command(output=self.base), success=False)
        self.assertEqual(source.read_bytes(), b"keep this content")
        if os.name == "posix":
            alias = self.base / "hard-output"
            os.link(source, alias)
            self.run_exe(self.command(output=alias), success=False)
            link = self.base / "symbolic-output"
            link.symlink_to(source)
            self.run_exe(self.command(output=link), success=False)
            folder = self.base / "redirect"
            folder.symlink_to(self.root, target_is_directory=True)
            self.run_exe(self.command(output=folder / "new.json"), success=False)
        blocked = self.base / "parent-file"
        blocked.write_text("not a directory")
        self.run_exe(self.command(output=blocked / "out.json"), success=False)
        self.assertEqual(source.read_bytes(), b"keep this content")

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "Requires unprivileged POSIX user")
    def test_permissions(self):
        source = self.put("unreadable", b"x")
        source.chmod(0)
        try:
            self.run_exe(self.command(), success=False)
        finally:
            source.chmod(0o600)
        folder = self.root / "denied"
        folder.mkdir()
        folder.chmod(0)
        try:
            self.run_exe(self.command(), success=False)
        finally:
            folder.chmod(0o700)
        denied = self.base / "denied-output"
        denied.mkdir()
        denied.chmod(0o500)
        try:
            self.run_exe(self.command(output=denied / "out.json"), success=False)
        finally:
            denied.chmod(0o700)

    @unittest.skipUnless(os.name == "posix", "POSIX byte filenames")
    def test_invalid_utf8(self):
        name = os.fsencode(self.root) + b"/invalid_\xff"
        with open(name, "wb") as stream:
            stream.write(b"x")
        self.run_exe(self.command(), success=False)

    def test_runtime_thread_limit(self):
        self.put("a", b"abc")
        self.put("b", b"abc")
        env = dict(os.environ, OMP_THREAD_LIMIT="2")
        self.run_exe(self.command(8), env=env)
        payload = json.loads(self.output.read_text())
        validate(payload, self.root, oracle(self.root), 8)
        self.assertLessEqual(payload["metrics"]["threads_actual"], 2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", required=True, type=Path)
    args, remaining = parser.parse_known_args()
    EXE = args.exe.resolve()
    unittest.main(argv=[__file__, *remaining], verbosity=2)
