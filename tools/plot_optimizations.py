"""Plot measured before/after runtimes and parameter sweeps, without rerunning benchmarks."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot(root, out):
    with (root / "summary.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    lookup = {(r["scenario"], r["method"], r["dataset"], int(r["threads"])): float(r["median_seconds"]) * 1000 for r in rows}
    threads = sorted({int(r["threads"]) for r in rows})
    methods = ["byte_compare", "full_hash", "multi_stage", "chunk_based"]
    datasets = [d for d in ("d1_small", "d2_large") if any(r["dataset"] == d for r in rows)]
    if not datasets:
        raise ValueError("Need d1_small or d2_large for runtime charts")
    out.mkdir(parents=True, exist_ok=False)
    fig, axes = plt.subplots(len(datasets), 4, figsize=(16, 4 * len(datasets)), squeeze=False)
    for i, dataset in enumerate(datasets):
        for j, method in enumerate(methods):
            ax = axes[i, j]
            for scenario, label, style in [("baseline", "Before", "o--"), ("optimized", "After", "o-")]:
                values = [lookup[scenario, method, dataset, t] for t in threads]
                ax.plot(threads, values, style, label=label)
            if method == "chunk_based" and ("hybrid", method, dataset, threads[0]) in lookup:
                ax.plot(threads, [lookup["hybrid", method, dataset, t] for t in threads], "s-", label="Hybrid (experimental)")
            ax.set(title=f"{method} / {dataset}", xlabel="Requested threads", ylabel="Median wall time (ms)", xticks=threads)
            ax.grid(alpha=.25)
            ax.legend()
    fig.suptitle("Before / after — same datasets, interleaved measurements")
    fig.tight_layout(rect=(0, 0, 1, .95))
    for suffix in ("png", "svg"):
        fig.savefig(out / f"before_after.{suffix}", dpi=160)
    plt.close(fig)
    sweep = [r for r in rows if r["scenario"].startswith(("chunk_", "sample_")) and r["dataset"] == "d2_large"]
    if sweep:
        fig, axes = plt.subplots(1, 2, figsize=(12, 4))
        for ax, method, prefix in zip(axes, ("chunk_based", "multi_stage"), ("chunk_", "sample_")):
            scenarios = sorted({r["scenario"] for r in sweep if r["method"] == method}, key=lambda s: int(s.split("_")[1]))
            for scenario in scenarios:
                size = int(scenario.split("_")[1])
                ax.plot(threads, [lookup[scenario, method, "d2_large", t] for t in threads], "o-", label=f"{size // 1024} KiB")
            ax.set(title=f"{method} / d2_large", xlabel="Requested threads", ylabel="Median wall time (ms)", xticks=threads)
            ax.grid(alpha=.25)
            ax.legend()
        fig.suptitle("Parameter sweep — correctness checked for every run")
        fig.tight_layout()
        for suffix in ("png", "svg"):
            fig.savefig(out / f"parameter_sweep.{suffix}", dpi=160)
        plt.close(fig)
    print(f"Charts saved to {out.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plot(args.experiment, args.output)
