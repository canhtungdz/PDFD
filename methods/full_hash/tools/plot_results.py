"""Render standalone benchmark plots from summary.csv (requires matplotlib)."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

# Supports a workspace-local pip --target installation on Windows.
local_deps = Path(__file__).resolve().parents[3] / "build" / "python-deps"
if local_deps.is_dir():
    sys.path.insert(0, str(local_deps))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    with (args.results / "summary.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    available = {r["dataset"] for r in rows}
    names = ["d1_small", "d2_large", "d3_mixed",
             "d5_equal_size" if "d5_equal_size" in available else "d5_same_size_unique",
             "d6_same_ends" if "d6_same_ends" in available else "d6_same_edges"]
    environment = json.loads((args.results / "environment.json").read_text(encoding="utf-8"))
    counts = sorted({int(r["threads"]) for r in rows})
    repeats = environment["runs"]
    shared = "dataset_manifest_sha256" in environment
    source = "shared D1-D8" if shared else "legacy private datasets"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    for field, ylabel, filename in (
        ("median_total_s", "Median total runtime (s)", "runtime"),
        ("speedup", "Speedup vs same-schedule 1 thread", "speedup"),
        ("efficiency_percent", "Parallel efficiency (%)", "efficiency"),
    ):
        fig, axes = plt.subplots(2, 3, figsize=(13, 7))
        for ax, name in zip(axes.flat, names):
            if name not in available:
                ax.axis("off")
                continue
            for schedule in ("static", "dynamic"):
                values = sorted((r for r in rows if r["dataset"] == name and r["schedule"] == schedule),
                                key=lambda r: int(r["threads"]))
                if values:
                    ax.plot([int(r["threads"]) for r in values], [float(r[field]) for r in values],
                            marker="o", label=schedule)
            if field == "speedup":
                ax.plot(counts, counts, "--", color="0.6", label="ideal")
            ax.set_title(name)
            ax.set_xticks(counts)
            ax.set_xlabel("Threads")
            ax.set_ylabel(ylabel)
            ax.grid(alpha=0.2)
            ax.legend()
        axes.flat[-1].axis("off")
        fig.suptitle(f"Full-file SHA-256 + byte verification | {source} | warm-cache | {repeats} runs")
        fig.tight_layout()
        fig.savefig(args.results / f"{filename}.png", dpi=160)
        fig.savefig(args.results / f"{filename}.svg")
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4))
    schedules = {r["schedule"] for r in rows}
    ratio_schedule = "dynamic" if "dynamic" in schedules else sorted(schedules)[0]
    for threads in counts:
        selected = sorted((r for r in rows if r["schedule"] == ratio_schedule and r["dataset"].startswith("d4_")),
                          key=lambda r: int(re.search(r"(\d+)$", r["dataset"])[1]))
        values = [r for r in selected if int(r["threads"]) == threads]
        ax.plot([int(re.search(r"(\d+)$", r["dataset"])[1]) for r in values], [float(r["median_total_s"]) for r in values],
                marker="o", label=f"{threads} threads")
    ax.set(xlabel="Redundant copies beyond first / all paths (%)", ylabel="Median total runtime (s)",
           title=f"Duplicate ratio | {source} | {ratio_schedule} schedule")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(args.results / "duplicate_ratio.png", dpi=160)
    fig.savefig(args.results / "duplicate_ratio.svg")
    print("Saved runtime, speedup, efficiency and duplicate-ratio plots.")

if __name__ == "__main__":
    main()
