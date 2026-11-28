"""Graphical abstract for the M21 repair-focused manuscript."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
AN = json.loads((ROOT / "experiments_M20" / "analysis_M20.json").read_text(encoding="utf8"))
OUT = ROOT / "03_图表" / "figures_M21"
OUT.mkdir(parents=True, exist_ok=True)


def ga():
    fig, ax = plt.subplots(figsize=(S.PRINT_WIDTH_IN, 2.55))
    ax.set(xlim=(0, 100), ylim=(0, 40)); ax.axis("off")
    ax.text(1.5, 38.2, "Completion-triggered repair of airport ground-service reservations",
            fontsize=8.4, fontweight="bold", color=S.INK, va="top")
    for x, width in ((1, 31), (34, 30), (66.5, 32.5)):
        S.card(ax, x, 5.5, width, 29.0)

    ax.text(3, 32.2, "1  RE-ADMIT THE SUFFIX", fontsize=7.4, fontweight="bold", color=S.INK)
    ax.text(3, 29.0, "executed prefix stays fixed", fontsize=7.2, color=S.MUTED)
    for y, hold, end, color, label in ((21.5, 25, 31, S.PROPOSED_LIGHT, "static"),
                                       (14.5, 16, 22, S.PROPOSED, "repair")):
        ax.add_patch(Rectangle((9, y - 1.5), 8, 3.0, facecolor=S.POSITIVE_LIGHT, edgecolor="none"))
        if hold > 17:
            ax.add_patch(Rectangle((17, y - 1.5), hold - 17, 3.0, facecolor=S.BASELINE_LIGHT, edgecolor="none"))
        ax.add_patch(Rectangle((hold, y - 1.5), end - hold, 3.0, facecolor=color, edgecolor="none"))
        ax.text(3, y, label, fontsize=7.2, color=S.MUTED, va="center")
    ax.plot([17, 17], [12.2, 24.0], color=S.HIGHLIGHT, lw=.8, ls=(0, (3, 2)))
    ax.text(17, 24.7, "observed completion", fontsize=7.2, color=S.HIGHLIGHT, ha="center")
    ax.text(3, 9.6, "atomic in-memory install + export recheck", fontsize=7.2, color=S.INK)

    ax.text(36, 32.2, "2  TEST THE POLICY EFFECT", fontsize=7.4, fontweight="bold", color=S.INK)
    primary = AN["old"]["primary"]["JH_h6"]
    transfer = AN["transfer"]
    labels = ["Retained", "Key", "EDD", "Nearest"]
    values = [primary["mean"], AN["exogenous_longest_path"]["pair_JH"]["mean"],
              transfer["EDD"]["pair_JH"]["mean"], transfer["NEAREST"]["pair_JH"]["mean"]]
    lows = [primary["lo"], AN["exogenous_longest_path"]["pair_JH"]["lo"],
            transfer["EDD"]["pair_JH"]["lo"], transfer["NEAREST"]["pair_JH"]["lo"]]
    highs = [primary["hi"], AN["exogenous_longest_path"]["pair_JH"]["hi"],
             transfer["EDD"]["pair_JH"]["hi"], transfer["NEAREST"]["pair_JH"]["hi"]]
    axp = ax.inset_axes([.365, .39, .27, .42])
    for i, (value, lo, hi) in enumerate(zip(values, lows, highs)):
        axp.plot([lo, hi], [i, i], color=S.PROPOSED, lw=1.0)
        axp.plot(value, i, "o", ms=3.2, color=S.PROPOSED)
    axp.axvline(0, color=S.BASELINE, lw=.6, ls=(0, (3, 2)))
    axp.set_yticks(range(4)); axp.set_yticklabels(labels, fontsize=6.8)
    axp.invert_yaxis(); axp.set_xlim(-32, 2); axp.set_xticks([-30, -20, -10, 0])
    axp.tick_params(labelsize=6.8, length=1.6, pad=1)
    axp.set_xlabel("ΔJ$_H$ (min)", fontsize=7.0, labelpad=1)
    for spine in ("top", "right"):
        axp.spines[spine].set_visible(False)
    ax.text(36, 7.8, "20 seed bundles; disjoint-seed transfer", fontsize=7.2, color=S.INK)

    ax.text(68.5, 32.2, "3  BOUND THE CLAIM", fontsize=7.4, fontweight="bold", color=S.INK)
    ax.text(68.5, 25.3, "−25.4 min", fontsize=15, color=S.PROPOSED, fontweight="bold", va="center")
    ax.text(68.5, 20.7, "six-hour $J_H$ (95% CI −27.6 to −23.3)", fontsize=7.2, color=S.MUTED)
    ax.text(68.5, 16.0, "6.19 → 7.50", fontsize=10, color=S.INK, va="center")
    ax.text(68.5, 12.3, "modeled stand-service completions (of 8)", fontsize=7.2, color=S.MUTED)
    ax.text(68.5, 8.6, "Synthetic workload; no airport-capacity claim", fontsize=7.2, color=S.HIGHLIGHT)
    ax.text(1.5, 2.0, "20 seed bundles · 800 retained + 320 transfer runs · corrected M20 sensitivity studies · separately implemented export recheck",
            fontsize=7.2, color=S.MUTED, va="bottom")
    S.save(fig, "Graphical_Abstract", OUT)


if __name__ == "__main__":
    ga()
    print("ga M20 done")
