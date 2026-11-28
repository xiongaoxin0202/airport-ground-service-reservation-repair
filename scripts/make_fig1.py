"""Fig. 1: study framework, repair mechanism and evidence chain."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt

import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "03_图表" / "figures_M21"


def fig1():
    fig, ax = plt.subplots(figsize=(S.PRINT_WIDTH_IN, 2.55))
    ax.set(xlim=(0, 100), ylim=(0, 42)); ax.axis("off")
    ax.text(1.5, 40.5, "Study framework and evidence chain", fontsize=8.6,
            fontweight="bold", color=S.INK, va="top")

    cards = [
        ("1  MODEL", "Complete-trip\nreservation", "Policy-known bound\nBody, crew and zone\ncalendars"),
        ("2  TRIGGER", "Observed service\ncompletion", "Executed prefix fixed\nOther commitments\nunchanged"),
        ("3  REPAIR", "Suffix-only\ntranslation", "Original route/speed\nFallback retained"),
        ("4  VERIFY", "Atomic install +\nexport recheck", "Body, resource, zone\nand repair-record\naudits"),
    ]
    left, width, gap = 1.5, 22.2, 3.3
    for i, (label, title, body) in enumerate(cards):
        x = left + i * (width + gap)
        S.card(ax, x, 20.0, width, 16.2, face=S.PANEL, edge="#CFD8E3", lw=.7, radius=1.0)
        ax.text(x + 1.4, 33.7, label, fontsize=7.0, fontweight="bold", color=S.PROPOSED, va="top")
        ax.text(x + 1.4, 30.6, title, fontsize=7.3, fontweight="bold", color=S.INK, va="top", linespacing=1.05)
        ax.text(x + 1.4, 24.9, body, fontsize=6.5, color=S.MUTED, va="top", linespacing=1.1)
        if i < 3:
            S.arrow(ax, (x + width + .25, 28.0), (x + width + gap - .25, 28.0),
                    color=S.MUTED, lw=.8, ms=7)

    evidence = [
        ("PAIRED POLICY EFFECT", "6.19 → 7.50", "completions; ΔJ_H = −25.4 min"),
        ("ROBUSTNESS", "Key + transfer", "release key; EDD/nearest\non disjoint seeds"),
        ("SCALING", "320 / 320", "audited scaling runs\nN = 8–64"),
    ]
    for i, (label, value, note) in enumerate(evidence):
        x = left + i * 32.8
        S.card(ax, x, 2.0, 31.0, 14.2, face="white", edge="#CFD8E3", lw=.7, radius=1.0)
        ax.text(x + 1.5, 14.0, label, fontsize=6.9, fontweight="bold", color=S.MUTED, va="top")
        ax.text(x + 1.5, 10.7, value, fontsize=10.8, fontweight="bold", color=S.PROPOSED, va="top")
        ax.text(x + 1.5, 6.2, note, fontsize=6.7, color=S.INK, va="top")

    S.save(fig, "Fig1_Research_Design", OUT)


if __name__ == "__main__":
    fig1()
    print("fig1 M21 framework + evidence chain")
