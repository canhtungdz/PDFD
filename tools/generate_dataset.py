"""Generate shared, seeded D1-D8 datasets and independent byte-content ground truth.

Used by all four methods. Generated files and manifest contain no method-specific data.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import shutil


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def oracle(directory):
    """Exact bytes are dictionary keys: ground truth does not trust hash equality."""
    buckets, inventory = {}, []
    for current, _, names in os.walk(directory, followlinks=False):
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or not path.is_file():
                continue
            content = path.read_bytes()
            relative = path.relative_to(directory).as_posix()
            buckets.setdefault(content, []).append(relative)
            inventory.append({"path": relative, "size_bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
    groups = sorted(
        ({"size_bytes": len(content), "files": sorted(paths)}
         for content, paths in buckets.items() if len(paths) >= 2),
        key=lambda group: group["files"][0],
    )
    return groups, sorted(inventory, key=lambda item: item["path"])


def generate(args):
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    rng = random.Random(args.seed)
    cases = {}

    def put(case, name, content):
        path = root / case / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def repeated(case, count, size, ratio):
        # ratio = redundant copies / all paths; each copy references an existing file.
        copies = round(count * ratio)
        unique = count - copies
        originals = []
        for index in range(unique):
            originals.append(put(case, f"original/{index:05}.bin", rng.randbytes(size)))
        for index in range(copies):
            path = root / case / "copies" / f"{index:05}.bin"
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(originals[index % unique], path)

    repeated("d1_small", args.small_files, 4096, 0.2)
    repeated("d2_large", 8, args.large_mib * 1024 * 1024, 0.5)
    for index, size in enumerate((0, 1, 4096, 65536, 131073, 1048576) * 8):
        content = rng.randbytes(size)
        put("d3_mixed", f"{index:03}.bin", content)
        if index % 3 == 0:
            put("d3_mixed", f"copy/{index:03}.bin", content)
    for percentage in (0, 20, 50, 80):
        repeated(f"d4_ratio_{percentage}", 200, 4096, percentage / 100)
    repeated("d5_equal_size", 64, 131072, 0)
    head, tail = rng.randbytes(65536), rng.randbytes(65536)
    for index in range(12):
        middle = rng.randbytes(65536)
        put("d6_same_ends", f"{index:02}.bin", head + middle + tail)
        if index < 2:
            put("d6_same_ends", f"copy/{index:02}.bin", head + middle + tail)
    for name, content in {
        "empty_a": b"", "nested/empty_b": b"", "byte_a": b"\xff", "byte_b": b"\xff",
        "tiếng Việt/ảnh.bin": b"unicode\x00payload", ".hidden": b"unicode\x00payload",
        'quote"and\nnewline.bin': b"unicode\x00payload", "single": b"unique",
    }.items():
        put("d7_edges", name, content)
    original = put("d8_links", "original.bin", rng.randbytes(65536))
    put("d8_links", "copy.bin", original.read_bytes())
    os.link(original, original.parent / "hardlink.bin")
    (original.parent / "symlink.bin").symlink_to("original.bin")
    (original.parent / "loop").symlink_to(".", target_is_directory=True)
    (original.parent / "dangling").symlink_to("missing.bin")

    for directory in sorted(root.iterdir()):
        if directory.is_dir():
            groups, inventory = oracle(directory)
            cases[directory.name] = {
                "duplicate_groups": groups, "inventory": inventory,
                "files": len(inventory), "total_bytes": sum(item["size_bytes"] for item in inventory),
            }
    manifest = {"schema_version": "1.0", "seed": args.seed,
                "generator": {"small_files": args.small_files, "large_mib": args.large_mib}, "datasets": cases}
    write_json(root / "manifest.json", manifest)
    print(f"Generated {len(cases)} datasets at {root}; manifest is outside each scanned dataset.")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def add_generator_arguments(parser):
    parser.add_argument("--root", type=Path, required=True, help="new dataset suite directory, e.g. datasets/common")
    parser.add_argument("--seed", type=int, default=20261030)
    parser.add_argument("--small-files", type=positive, default=1000)
    parser.add_argument("--large-mib", type=positive, default=8)


def verify(root):
    root = root.resolve(strict=True)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "1.0" or not manifest.get("datasets"):
        raise ValueError("Invalid dataset manifest")
    for name, reference in sorted(manifest["datasets"].items()):
        if Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid dataset name in manifest")
        directory = root / name
        if not directory.is_dir() or directory.is_symlink():
            raise ValueError(f"Missing dataset directory: {name}")
        groups, inventory = oracle(directory)
        if (groups != reference["duplicate_groups"] or inventory != reference["inventory"]
                or len(inventory) != reference["files"]
                or sum(item["size_bytes"] for item in inventory) != reference["total_bytes"]):
            raise ValueError(f"Dataset differs from manifest: {name}")
    print(f"Verified {len(manifest['datasets'])} datasets against shared ground truth at {root}")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_generator_arguments(parser)
    parser.add_argument("--verify", action="store_true", help="check an existing suite without modifying it")
    args = parser.parse_args()
    try:
        if args.verify:
            verify(args.root)
        else:
            generate(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"generate_dataset: {error}\n")


if __name__ == "__main__":
    main()
