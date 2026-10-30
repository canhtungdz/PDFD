"""Check the shared fixture suite, independent of any C++ method."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from generate_dataset import generate, verify


class SharedDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="shared-dataset-tests-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name) / "suite"
        with redirect_stdout(StringIO()):
            generate(argparse.Namespace(root=cls.root, seed=310, small_files=8, large_mib=1))
        cls.manifest = json.loads((cls.root / "manifest.json").read_text())

    def test_all_eleven_cases_and_manifest_outside_inputs(self):
        expected = {"d1_small", "d2_large", "d3_mixed", "d5_equal_size", "d6_same_ends", "d7_edges", "d8_links"}
        expected.update(f"d4_ratio_{value}" for value in (0, 20, 50, 80))
        self.assertEqual(set(self.manifest["datasets"]), expected)
        for name in expected:
            self.assertFalse((self.root / name / "manifest.json").exists())
            for item in self.manifest["datasets"][name]["inventory"]:
                self.assertFalse(Path(item["path"]).is_absolute())
                self.assertNotIn("..", Path(item["path"]).parts)

    def test_manifest_verification_is_read_only(self):
        before = (self.root / "manifest.json").read_bytes()
        with redirect_stdout(StringIO()):
            verify(self.root)
        self.assertEqual((self.root / "manifest.json").read_bytes(), before)

    def test_same_seed_and_settings_reproduce_manifest(self):
        other = Path(self.temporary.name) / "replica"
        with redirect_stdout(StringIO()):
            generate(argparse.Namespace(root=other, seed=310, small_files=8, large_mib=1))
        self.assertEqual(json.loads((other / "manifest.json").read_text()), self.manifest)

    def test_requested_file_sizes_and_duplicate_ratios(self):
        cases = self.manifest["datasets"]
        self.assertEqual(cases["d1_small"]["files"], 8)
        self.assertEqual(cases["d2_large"]["files"], 8)
        self.assertEqual({item["size_bytes"] for item in cases["d2_large"]["inventory"]}, {1048576})
        for percentage in (0, 20, 50, 80):
            case = cases[f"d4_ratio_{percentage}"]
            redundant = sum(len(group["files"]) - 1 for group in case["duplicate_groups"])
            self.assertEqual(case["files"], 200)
            self.assertEqual(redundant, percentage * 2)
        self.assertEqual(cases["d5_equal_size"]["duplicate_groups"], [])

    def test_same_ends_different_middles(self):
        contents = [path.read_bytes() for path in (self.root / "d6_same_ends").glob("*.bin")]
        self.assertEqual(len(contents), 12)
        self.assertEqual(len({content[:65536] for content in contents}), 1)
        self.assertEqual(len({content[-65536:] for content in contents}), 1)
        self.assertEqual(len({content[65536:-65536] for content in contents}), 12)
        self.assertEqual(len(self.manifest["datasets"]["d6_same_ends"]["duplicate_groups"]), 2)

    def test_edge_cases_and_links(self):
        edges = self.manifest["datasets"]["d7_edges"]
        self.assertEqual(edges["files"], 8)
        self.assertEqual(len(edges["duplicate_groups"]), 3)
        self.assertIn(".hidden", {item["path"] for item in edges["inventory"]})
        links = self.root / "d8_links"
        self.assertEqual(os.stat(links / "original.bin").st_ino, os.stat(links / "hardlink.bin").st_ino)
        self.assertTrue((links / "symlink.bin").is_symlink())
        self.assertTrue((links / "loop").is_symlink())
        self.assertTrue((links / "dangling").is_symlink())
        self.assertEqual(self.manifest["datasets"]["d8_links"]["files"], 3)

    def test_existing_directory_is_not_overwritten(self):
        with self.assertRaises(FileExistsError):
            generate(argparse.Namespace(root=self.root, seed=999, small_files=8, large_mib=1))
        self.assertEqual(json.loads((self.root / "manifest.json").read_text()), self.manifest)

    def test_changed_data_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="shared-dataset-damaged-") as directory:
            root = Path(directory)
            case = root / "d1_small"
            case.mkdir()
            (case / "changed.bin").write_bytes(b"unexpected")
            (root / "manifest.json").write_text(json.dumps({"schema_version": "1.0", "datasets": {
                "d1_small": self.manifest["datasets"]["d1_small"]}}))
            with self.assertRaisesRegex(ValueError, "differs from manifest"):
                verify(root)

    def test_cli_rejects_invalid_sizes_before_creating_data(self):
        for option in ("--small-files", "--large-mib"):
            root = Path(self.temporary.name) / "invalid"
            run = subprocess.run([sys.executable, str(TOOLS / "generate_dataset.py"), "--root", str(root), option, "0"],
                                 capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
