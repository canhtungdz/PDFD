"""Contract tests with independent byte-content ground truth; standard library only."""

import argparse
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest


def ground_truth(root):
    buckets = {}
    for directory, _, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            content = path.read_bytes()
            buckets.setdefault(content, []).append(path.relative_to(root).as_posix())
    return sorted(
        ({"size_bytes": len(content), "files": sorted(paths)}
         for content, paths in buckets.items() if len(paths) >= 2),
        key=lambda group: group["files"][0],
    )


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = EXECUTABLE

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="multi-stage-contract-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.input = self.root / "input"
        self.input.mkdir()
        self.output = self.root / "results" / "nested" / "result.json"

    def put(self, name, data):
        path = self.input / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def invoke(self, threads=4, output=None, input_path=None):
        return subprocess.run(
            [str(self.exe), "--input", str(input_path or self.input), "--threads", str(threads),
             "--output", str(output or self.output)],
            text=True, capture_output=True, timeout=30,
        )

    def valid(self, threads=4):
        expected = ground_truth(self.input)
        before = {str(path): path.read_bytes() for path in self.input.rglob("*") if path.is_file() and not path.is_symlink()}
        run = self.invoke(threads)
        self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["method"], "multi_stage")
        self.assertEqual(data["threads"], threads)
        self.assertGreaterEqual(data["threads_actual"], 1)
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["duplicate_groups"], expected)
        self.assertEqual([stage["name"] for stage in data["metrics"]["stages"]],
                         ["size", "first_64k", "last_64k", "full_sha256", "verify_bytes"])
        self.assertEqual(data["metrics"]["bytes_read"], sum(stage["bytes_read"] for stage in data["metrics"]["stages"]))
        for name, content in before.items():
            self.assertEqual(Path(name).read_bytes(), content)
        return data

    def test_help(self):
        run = subprocess.run([str(self.exe), "--help"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0)
        self.assertIn("--threads", run.stdout)

    def test_empty_directory(self):
        self.assertEqual(self.valid()["duplicate_groups"], [])

    def test_single_file(self):
        self.put("only.bin", b"one file")
        self.assertEqual(self.valid()["duplicate_groups"], [])

    def test_equal_size_different_bytes_and_different_sizes(self):
        for name, data in {"a": b"ABCD", "b": b"ABCE", "c": b"ABC", "d": b"ABCDE"}.items():
            self.put(name, data)
        self.assertEqual(self.valid()["duplicate_groups"], [])

    def test_multiple_copies_and_empty_files(self):
        for name in ("copy/a.bin", "b.bin", ".hidden"):
            self.put(name, b"\x00\xff\nidentical")
        for name in ("empty1", "nested/empty2", "empty3"):
            self.put(name, b"")
        self.assertEqual(len(self.valid()["duplicate_groups"]), 2)

    def test_unicode_and_json_escaping(self):
        for name in ('tiếng Việt/ảnh.bin', 'quote".bin', "line\nbreak\t.bin", "back\\slash.bin"):
            self.put(name, b"same binary\x00\xff")
        self.valid()

    def test_short_files_and_sample_boundaries(self):
        for size in (0, 1, 65535, 65536, 65537, 131071, 131072, 131073, 262145):
            for copy in range(2):
                self.put(f"size_{size}/copy_{copy}", (b"\x00\xffxy" * ((size + 3) // 4))[:size])
        self.valid()

    def test_filters_are_applied_in_order_and_middle_is_checked(self):
        head, middle, tail = b"A" * 65536, b"M" * 65536, b"Z" * 65536
        for name, content in {
            "a": head + middle + tail, "a_copy": head + middle + tail,
            "head_diff": b"H" * 65536 + middle + tail,
            "tail_diff": head + middle + b"Y" * 65536,
            "middle_diff": head + b"N" * 65536 + tail,
        }.items():
            self.put(name, content)
        stages = self.valid()["metrics"]["stages"]
        self.assertEqual([stage["surviving_files"] for stage in stages], [5, 4, 3, 2, 2])
        self.assertEqual(stages[3]["bytes_read"], 3 * 196608)

    def test_symlinks_are_skipped_and_hardlinks_included(self):
        original = self.put("original", b"duplicate")
        os.link(original, self.input / "hardlink")
        (self.input / "file_link").symlink_to(original)
        (self.input / "directory_loop").symlink_to(self.input, target_is_directory=True)
        (self.input / "dangling").symlink_to(self.root / "missing")
        data = self.valid()
        self.assertEqual(data["duplicate_groups"][0]["files"], ["hardlink", "original"])
        self.assertEqual(data["metrics"]["files_scanned"], 2)

    def test_special_files_are_skipped(self):
        os.mkfifo(self.input / "pipe")
        self.assertEqual(self.valid()["metrics"]["files_scanned"], 0)

    def test_thread_counts_and_repeated_runs_have_identical_groups(self):
        rng = random.Random(310)
        contents = [rng.randbytes(size) for size in (1, 4096, 131073, 524289)]
        for index in range(40):
            self.put(f"nested/{index:03}.bin", contents[index % len(contents)])
        expected = None
        for threads in (1, 2, 4, 8):
            for _ in range(2):
                groups = self.valid(threads)["duplicate_groups"]
                if expected is None:
                    expected = groups
                self.assertEqual(groups, expected)

    def test_invalid_thread_values(self):
        for threads in ("0", "-1", "1.5", "abc", "2junk", "2147483648", "+2", " 2"):
            with self.subTest(threads=threads):
                run = self.invoke(threads)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("positive integer", run.stderr)
                self.assertFalse(self.output.exists())

    def test_missing_unknown_duplicate_and_empty_arguments(self):
        for arguments in ([], ["--input"], ["--unknown"], ["--input", ""],
                          ["--input", str(self.input), "--input", str(self.input)]):
            with self.subTest(arguments=arguments):
                run = subprocess.run([str(self.exe), *arguments], capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertTrue(run.stderr)

    def test_missing_or_non_directory_input(self):
        regular = self.put("a", b"data")
        for input_path in (self.root / "missing", regular):
            self.assertNotEqual(self.invoke(input_path=input_path).returncode, 0)
        self.assertFalse(self.output.exists())

    def test_output_inside_input_is_rejected_without_modifying_source(self):
        source = self.put("a", b"keep me")
        for output in (source, self.input / "new" / "result.json"):
            run = self.invoke(output=output)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("outside", run.stderr)
        self.assertEqual(source.read_bytes(), b"keep me")
        self.assertFalse((self.input / "new").exists())

    def test_output_parent_symlink_into_input_is_rejected(self):
        alias = self.root / "alias"
        alias.symlink_to(self.input, target_is_directory=True)
        self.assertNotEqual(self.invoke(output=alias / "out.json").returncode, 0)
        self.assertFalse((self.input / "out.json").exists())

    def test_output_symlink_and_hardlink_to_input_are_rejected(self):
        source = self.put("a", b"keep source")
        symbolic = self.root / "symbolic.json"
        symbolic.symlink_to(source)
        hard = self.root / "hard.json"
        os.link(source, hard)
        for output in (symbolic, hard):
            self.assertNotEqual(self.invoke(output=output).returncode, 0)
        self.assertEqual(source.read_bytes(), b"keep source")

    def test_output_directory_or_non_directory_parent_fails(self):
        blocker = self.root / "blocker"
        blocker.write_text("preserve")
        for output in (self.root, blocker / "out.json"):
            self.assertNotEqual(self.invoke(output=output).returncode, 0)
        self.assertEqual(blocker.read_text(), "preserve")

    def test_existing_output_can_be_replaced(self):
        self.output.parent.mkdir(parents=True)
        self.output.write_text("old")
        self.put("a", b"same")
        self.put("b", b"same")
        self.valid()
        self.assertEqual(list(self.output.parent.glob(".dedup_multi.*")), [])

    @unittest.skipIf(os.geteuid() == 0, "root can bypass file permissions")
    def test_unreadable_unique_file_fails_and_preserves_old_output(self):
        path = self.put("unreadable", b"unique size")
        self.output.parent.mkdir(parents=True)
        self.output.write_text("old result")
        path.chmod(0)
        try:
            run = self.invoke()
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("Cannot open", run.stderr)
            self.assertEqual(self.output.read_text(), "old result")
        finally:
            path.chmod(0o600)

    @unittest.skipIf(os.geteuid() == 0, "root can bypass directory permissions")
    def test_unreadable_directory_fails(self):
        path = self.put("private/a", b"data").parent
        path.chmod(0)
        try:
            self.assertNotEqual(self.invoke().returncode, 0)
            self.assertFalse(self.output.exists())
        finally:
            path.chmod(0o700)

    def test_randomized_datasets_against_byte_oracle(self):
        rng = random.Random(20261030)
        for index in range(80):
            size = rng.choice((0, 1, 100, 4096, 70000))
            self.put(f"{index // 10}/{index}.bin", bytes([rng.randrange(5)]) * size)
        self.valid()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    options, remaining = parser.parse_known_args()
    EXECUTABLE = options.exe.resolve()
    unittest.main(argv=[__file__, *remaining], verbosity=2)
