"""M21 repair-enabled scaling figure."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "experiments_M21/scaling_M21.json").read_text(encoding="utf8"))
OUT = ROOT / "03_图表" / "figures_M21"


def clean(ax):
    ax.grid(axis="y", color=S.GRID, lw=.55, zorder=0)
    ax.tick_params(length=2.2, width=.6, color="#9AA5B1")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sizes = DATA["design"]["sizes"]
    x = np.arange(len(sizes))
    fig, axs = plt.subplots(1, 3, figsize=(S.PRINT_WIDTH_IN, 2.55), gridspec_kw={"wspace": .34})
    colors = {"FIFO": S.BASELINE, "REPAIR_FIFO": S.PROPOSED}
    labels = {"FIFO": "Static FIFO", "REPAIR_FIFO": "Repaired FIFO"}
    for method in ("FIFO", "REPAIR_FIFO"):
        values = [DATA["by_size_method"][f"{n}:{method}"]["runtime_s"] for n in sizes]
        means = np.array([v["p50"] for v in values])
        lower = means - np.array([v["min"] for v in values])
        upper = np.array([v["max"] for v in values]) - means
        axs[0].errorbar(x, means, yerr=[lower, upper], fmt="o-", ms=4.2, lw=1.1,
                        color=colors[method], capsize=2, elinewidth=.7, label=labels[method])
    axs[0].set_xticks(x); axs[0].set_xticklabels([str(n) for n in sizes])
    axs[0].set_xlabel("Flights per scenario (N)"); axs[0].set_ylabel("Engine-loop time (s)")
    axs[0].set_title("a  Runtime", loc="left", fontsize=8.2, pad=5)
    axs[0].legend(frameon=False, fontsize=6.8, loc="upper left", handlelength=1.0)
    clean(axs[0])

    for method in ("FIFO", "REPAIR_FIFO"):
        values = [DATA["by_size_method"][f"{n}:{method}"]["peak_dynamic_intervals"] for n in sizes]
        means = np.array([v["p50"] for v in values])
        axs[1].plot(x, means, "o-", ms=4.2, lw=1.1, color=colors[method], label=labels[method])
        axs[1].fill_between(x, [v["min"] for v in values], [v["max"] for v in values],
                            color=colors[method], alpha=.10, lw=0)
    axs[1].set_xticks(x); axs[1].set_xticklabels([str(n) for n in sizes])
    axs[1].set_xlabel("Flights per scenario (N)"); axs[1].set_ylabel("Peak dynamic intervals")
    axs[1].set_title("b  Calendar growth", loc="left", fontsize=8.2, pad=5)
    clean(axs[1])

    width = .34
    for offset, method in ((-width/2, "FIFO"), (width/2, "REPAIR_FIFO")):
        means = [DATA["by_size_method"][f"{n}:{method}"]["completed"]["mean"] for n in sizes]
        axs[2].bar(x+offset, means, width=width, color=colors[method], label=labels[method], zorder=3)
    axs[2].axhline(8, color=S.MUTED, lw=.6, ls=(0, (3, 2)))
    axs[2].set_xticks(x); axs[2].set_xticklabels([str(n) for n in sizes])
    axs[2].set_xlabel("Flights per scenario (N)"); axs[2].set_ylabel("Completed by 6 h")
    axs[2].set_title("c  Fixed-horizon completion", loc="left", fontsize=8.2, pad=5)
    axs[2].set_ylim(0, max(9, max(DATA["by_size_method"][f"{n}:REPAIR_FIFO"]["completed"]["mean"] for n in sizes)+1))
    clean(axs[2])
    slope = DATA["scaling_slopes"]["pooled"]["runtime_s"]["log2_ols_slope"]
    fig.text(.5, .015, f"320/320 audited runs; runtime log2(N) slope = {slope:.3f}. Shading/ranges are observed run ranges, not confidence intervals.",
             ha="center", fontsize=6.8, color=S.MUTED)
    fig.subplots_adjust(bottom=.25, top=.86, left=.095, right=.985)
    S.save(fig, "Fig13_Repair_Scaling", OUT)
    print("Fig13 M21 done")


if __name__ == "__main__":
    main()
