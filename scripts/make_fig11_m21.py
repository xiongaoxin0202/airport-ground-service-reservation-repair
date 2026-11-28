"""Rebuild M21 Fig. 11 from fresh high-resolution desktop-renderer captures."""
from __future__ import annotations

import os
from pathlib import Path

import matplotlib.pyplot as plt
from PIL import Image

import figstyle as S

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts"
OUT = ROOT / "03_图表" / "figures_M21"
NAME = "Fig11_Flight_Stage_Replay"

STAGES = [
    ("a", "(a) Arrival taxi", "t = 9.86 min"),
    ("b", "(b) Tow-in", "t = 19.96 min"),
    ("c", "(c) Ground service · 5 service links", "t = 63.67 min"),
    ("d", "(d) Pushback", "t = 89.63 min"),
    ("e", "(e) Departure taxi", "t = 98.14 min"),
    ("f", "(f) Takeoff roll", "t = 104.22 min"),
]


def main():
    plt.rcParams.update({
        "font.family": "Times New Roman", "font.size": 7.2,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    })
    width, height = S.PRINT_WIDTH_IN, 3.02
    left, right, gutter = 0.035, 0.035, 0.055
    col_w = (width - left - right - 2 * gutter) / 3
    source_w, source_h = 2784, 1635
    # Remove only empty upper sky; retain the complete aircraft, vehicles and ground context.
    crop = (0, 120, source_w, source_h)
    image_h = col_w * (crop[3] - crop[1]) / (crop[2] - crop[0])

    fig = plt.figure(figsize=(width, height), facecolor="white")
    fig.text(left / width, 1 - 0.025, "Flight F0008 · A319 · numerical full-cycle replay",
             ha="left", va="top", fontsize=8.4, color=S.INK)
    for i, ((letter, stage, time), path) in enumerate(zip(STAGES, sorted(SOURCE.glob("fig11_stage_*.png")), strict=True)):
        row, col = divmod(i, 3)
        x = left + col * (col_w + gutter)
        panel_top = 2.68 if row == 0 else 1.34
        fig.text(x / width, panel_top / height, stage, ha="left", va="top",
                 fontsize=7.4, color=S.INK)
        fig.text(x / width, (panel_top - 0.14) / height, time, ha="left", va="top",
                 fontsize=7.2, color=S.MUTED)
        image_top = panel_top - 0.26
        ax = fig.add_axes([x / width, (image_top - image_h) / height,
                           col_w / width, image_h / height])
        with Image.open(path) as image:
            ax.imshow(image.convert("RGB").crop(crop), interpolation="lanczos", aspect="equal")
        ax.set_axis_off()
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_color("#C9D2DB")
            spine.set_linewidth(0.45)
    S.save(fig, NAME, OUT)
    print(f"Wrote {NAME} from six 2784x1635 renderer captures")


if __name__ == "__main__":
    main()
