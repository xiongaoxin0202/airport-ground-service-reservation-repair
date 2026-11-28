"""M21 appendix compiler figure with grouped stage labels."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
BENCH = json.loads((ROOT / "experiments_M20/compiler_M20/benchmark_M20.json").read_text(encoding="utf8"))
STAGE = json.loads((ROOT / "experiments_M20/compiler_M20/compiler_layer_stage_report.json").read_text(encoding="utf8"))
OUT = ROOT / "03_图表/supplementary_figures_M21"


def clean(ax):
    ax.grid(axis="x", color=S.GRID, lw=.55, zorder=0)
    ax.tick_params(length=2.2, width=.6, color="#9AA5B1")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    modes = ["SCALAR", "BATCH_1", "BATCH_2", "BATCH_4", "BATCH_8"]
    labels = ["Scalar", "Batch 1", "2 threads", "4 threads", "8 threads"]
    summary = BENCH["summary"]
    med = np.array([summary[mode]["median_seconds"] for mode in modes])
    lo = np.array([summary[mode]["min_seconds"] for mode in modes])
    hi = np.array([summary[mode]["max_seconds"] for mode in modes])
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.45),
                            gridspec_kw={"width_ratios": [1.45, 1.05, 1.15], "wspace": .42})
    fig.subplots_adjust(left=.12, right=.98, top=.88, bottom=.20)
    ax = axs[0]; y = np.arange(5)
    colors = [S.HIGHLIGHT, "#6F9AC5", "#4E81B5", "#2E6398", S.PROPOSED]
    ax.barh(y, med, color=colors, height=.58, zorder=3)
    ax.errorbar(med, y, xerr=[med-lo, hi-med], fmt="none", ecolor=S.INK, capsize=2, lw=.6, zorder=4)
    for i, value in enumerate(med):
        ax.text(hi[i] + .8, i, f"{value:.1f}", va="center", fontsize=7.2, color=S.INK)
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=7.2); ax.invert_yaxis()
    ax.set_xlim(0, max(hi) * 1.22); ax.set_xlabel("Wall time (s)", fontsize=7.2)
    ax.set_title("a  Same-work compilation", loc="left", fontsize=8.2, pad=5); clean(ax)
    ax = axs[1]
    scalar = [1.0] + [BENCH["ratios"][mode]["scalar_median"] for mode in modes[1:]]
    batch = [np.nan] + [BENCH["ratios"][mode]["batch1_median"] for mode in modes[1:]]
    x = np.arange(5)
    ax.bar(x-.17, scalar, width=.34, color=S.PROPOSED, label="Scalar/mode", zorder=3)
    ax.bar(x+.17, batch, width=.34, color=S.BASELINE, label="Batch-1/mode", zorder=3)
    for i, value in enumerate(scalar):
        ax.text(i-.17, value+.28, f"{value:.1f}", ha="center", va="bottom",
                fontsize=6.8, color=S.PROPOSED)
    for i, value in enumerate(batch):
        if np.isfinite(value):
            ax.text(i+.38, value, f"{value:.1f}", ha="left", va="center",
                    fontsize=6.8, color=S.BASELINE,
                    bbox=dict(facecolor="white", edgecolor="none", pad=.15))
    ax.set_xticks(x); ax.set_xticklabels(["S", "B1", "B2", "B4", "B8"], fontsize=7.2)
    ax.set_ylabel("Median paired ratio", fontsize=7.2); ax.set_ylim(0, max(scalar)*1.22)
    ax.set_title("b  Speed ratios", loc="left", fontsize=8.2, pad=5)
    ax.legend(frameon=False, fontsize=6.8, loc="upper left", handlelength=.9)
    ax.grid(axis="y", color=S.GRID, lw=.55, zorder=0); ax.tick_params(length=2.2, width=.6, color="#9AA5B1")
    ax = axs[2]
    names = ["union", "validity", "polygons", "other"]
    shares = [STAGE["stage_share"]["union"] * 100,
              STAGE["stage_share"]["validity"] * 100,
              STAGE["stage_share"]["polygons"] * 100,
              sum(STAGE["stage_share"][name] for name in ("clip", "screen", "classify", "area_filter")) * 100]
    y = np.arange(len(names))
    ax.barh(y, shares, color=[S.PROPOSED, S.BASELINE, "#8FA8BF", "#C7D2DE"], height=.6, zorder=3)
    for i, value in enumerate(shares): ax.text(value+1.0, i, f"{value:.1f}", va="center", fontsize=7.0, color=S.INK)
    ax.set_yticks(y); ax.set_yticklabels(["Union", "Validity", "Polygons", "Other stages"], fontsize=7.0)
    ax.invert_yaxis(); ax.set_xlim(0, 100); ax.set_xlabel("Share of batched time (%)", fontsize=7.2)
    ax.set_title("c  Stage attribution", loc="left", fontsize=8.2, pad=5); clean(ax)
    S.save(fig, "FigS1_Compiler", OUT)
    print("FigS1 M21 done")


if __name__ == "__main__":
    main()
