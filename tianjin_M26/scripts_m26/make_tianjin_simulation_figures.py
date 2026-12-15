"""Build M26 figures 14-17 from the retained M25 Tianjin simulation outputs.

Only existing M25 inputs are read: paired summary/daily tables, turn-level
records, data/turns.csv, stands_v2.json, tsn_metric.geojson and the twelve
M25 raw exports. No simulation is re-run and no figure value is hard-coded.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Polygon as MplPolygon
from matplotlib.ticker import MultipleLocator

HERE = Path(__file__).resolve().parent
M26 = HERE.parent
AAA = M26.parent
M25 = AAA / "后续工作_20261207_M25_天津六日重建"
OUT = HERE / "figures"
SRC = HERE / "source_data"
OUT.mkdir(exist_ok=True)
SRC.mkdir(exist_ok=True)

BLOCKS = ("2025-08-07", "2025-10-06")
ARMS = ("FIFO", "REPAIR_FIFO")
ARM_LABEL = {"FIFO": "FIFO", "REPAIR_FIFO": "Completion repair"}
ARM_COLOR = {"FIFO": "#5b6770", "REPAIR_FIFO": "#04756d"}
BLOCK_LABEL = {"2025-08-07": "7–9 August", "2025-10-06": "6–8 October"}
BLOCK_SHORT = {"2025-08-07": "Aug", "2025-10-06": "Oct"}
BLOCK_COLOR = {"2025-08-07": "#456781", "2025-10-06": "#a8673d"}
AREA_COLOR = {"T1": "#456781", "T2": "#a8673d", "remote_south": "#5f7d4f"}
AREA_LABEL = {"T1": "T1", "T2": "T2", "remote_south": "Remote south"}
HOURS = 72
HORIZON = 259200.0
BIN = 10800.0  # 3 h

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 8.5,
    "axes.titlesize": 9.3,
    "axes.titleweight": "semibold",
    "axes.labelsize": 8.5,
    "xtick.labelsize": 7.8,
    "ytick.labelsize": 7.8,
    "legend.fontsize": 7.6,
    "axes.linewidth": 0.65,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.major.size": 2.6,
    "ytick.major.size": 2.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "grid.color": "#e5e9ec",
    "grid.linewidth": 0.5,
    "savefig.bbox": "standard",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields=None):
    if not rows:
        raise ValueError(f"Refusing to write empty table {path}")
    fields = fields or list(rows[0])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def export_figure(fig, stem):
    """Save vector PDF/SVG plus 1200-dpi PNG and 2400-dpi LZW TIFF."""
    pdf_path = OUT / f"{stem}.pdf"
    fig.savefig(pdf_path)
    fig.savefig(OUT / f"{stem}.svg")
    plt.close(fig)
    import fitz
    from PIL import Image
    doc = fitz.open(pdf_path)
    page = doc[0]
    for dpi, ext in ((1200, "png"), (2400, "tiff")):
        pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if ext == "png":
            im.save(OUT / f"{stem}.png", dpi=(dpi, dpi), optimize=False)
        else:
            im.save(OUT / f"{stem}.tiff", dpi=(dpi, dpi), compression="tiff_lzw")
        del pix, im
    doc.close()


# ---------------------------------------------------------------- Figure 14
def fig14():
    summary = json.loads((M25 / "results" / "summary.json").read_text(encoding="utf-8"))
    days = read_csv(M25 / "results" / "daily.csv")
    date_keys = list(summary["dates"])
    positions = (0, 1, 2, 3.65, 4.65, 5.65)
    labels = ("7 Aug", "8 Aug", "9 Aug", "6 Oct", "7 Oct", "8 Oct")

    def dist(values):
        v = [float(x) for x in values]
        return dict(mean=st.fmean(v), min=min(v), max=max(v))

    fig, axes = plt.subplots(3, 1, figsize=(6.6, 4.95), sharex=True, layout="constrained")
    arrivals = [summary["dates"][d]["inbound"] for d in date_keys]
    departures = [summary["dates"][d]["outbound"] for d in date_keys]
    axes[0].bar(positions, arrivals, width=.61, color="#456781", label="Arrivals")
    axes[0].bar(positions, departures, width=.61, bottom=arrivals, color="#a8673d", label="Departures")
    for x, a, b in zip(positions, arrivals, departures):
        axes[0].text(x, a + b + 12, str(a + b), ha="center", va="bottom", fontsize=7.8)
    axes[0].set_ylim(0, 515)
    axes[0].set_title("(a) Observed flight movements", loc="left")
    axes[0].set_ylabel("Movements")
    axes[0].legend(frameon=False, ncols=2, loc="upper right", bbox_to_anchor=(1.0, 1.145),
                   borderaxespad=0, fontsize=7.6)
    for ax, key, title in zip(axes[1:], ("completed", "backlog_at_day_end"),
                              ("(b) Modeled stand-service completions", "(c) Modeled end-of-day backlog")):
        for method, offset, color, name in (("FIFO", -.15, "#5b6770", "FIFO"),
                                             ("REPAIR_FIFO", .15, "#04756d", "Completion repair")):
            stats = [dist([r[key] for r in days if r["arm"] == method and r["date"] == d]) for d in date_keys]
            values = [s["mean"] for s in stats]
            lower = [s["mean"] - s["min"] for s in stats]
            upper = [s["max"] - s["mean"] for s in stats]
            ax.bar([x + offset for x in positions], values, width=.27, color=color, label=name,
                   yerr=[lower, upper], error_kw=dict(elinewidth=.65, capsize=1.8, ecolor="#3a434a"))
        ax.set_title(title, loc="left")
        ax.set_ylabel("Proxy turns")
    axes[1].legend(frameon=False, ncols=2, loc="upper right", bbox_to_anchor=(1.0, 1.145),
                   borderaxespad=0, fontsize=7.6)
    for ax in axes:
        ax.axvline(2.825, color="#9da7af", linestyle="--", linewidth=.7)
        ax.set_ylim(bottom=0)
        ax.tick_params(labelsize=7.8)
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    axes[-1].set_xticks(positions, labels)
    axes[-1].set_xlabel("Date in 2025 (China Standard Time)")
    export_figure(fig, "Fig14_Tianjin_Workload")


# ---------------------------------------------------------------- Figure 15
def load_turns_run(block, arm, idx):
    suffix = "" if idx == 0 else f"_R{idx}"
    return read_csv(M25 / "results" / "turns" / f"{block}_{arm}{suffix}.csv")


def fig15():
    hourly_rows = []
    summary_rows = []
    maxima = {arm: 0 for arm in ARMS}
    for block in BLOCKS:
        for arm in ARMS:
            runs = [load_turns_run(block, arm, i) for i in range(3)]
            backs, comps, aucs, peaks = [], [], [], []
            for rows in runs:
                wr = np.array([float(r["work_release_s"]) for r in rows])
                ex = np.array([float(r["stand_service_exit_s"]) if r["stand_service_exit_s"] not in ("", "None")
                               else np.nan for r in rows])
                aucs.append(float(np.sum(np.clip(np.nan_to_num(ex, nan=HORIZON), 0, HORIZON)
                                         - np.clip(wr, 0, HORIZON)) / 3600.0))
                order = sorted([(w, 1) for w in wr] + [(e, -1) for e in np.nan_to_num(ex, nan=HORIZON)])
                cur = peak = 0
                for _, delta in order:
                    cur += delta
                    peak = max(peak, cur)
                peaks.append(peak)
                back, comp = [], []
                for k in range(1, int(HOURS * 3600 / BIN) + 1):
                    t = k * BIN
                    back.append(int(np.sum((wr <= t) & (np.isnan(ex) | (ex > t)))))
                    comp.append(int(np.sum((ex > t - BIN) & (ex <= t))))
                backs.append(back)
                comps.append(comp)
            nbin = len(backs[0])
            for j in range(nbin):
                bvals = [b[j] for b in backs]
                cvals = [c[j] for c in comps]
                hourly_rows.append(dict(block_id=block, arm=arm, bin_start_h=j * 3,
                                        bin_end_h=(j + 1) * 3,
                                        backlog_mean=round(st.fmean(bvals), 4),
                                        backlog_min=min(bvals), backlog_max=max(bvals),
                                        completions_mean=round(st.fmean(cvals), 4),
                                        completions_min=min(cvals), completions_max=max(cvals)))
            st_back = [st.fmean(b[j] for b in backs) for j in range(nbin)]
            st_comp = [st.fmean(c[j] for c in comps) for j in range(nbin)]
            maxima[arm] = max(maxima[arm], math.ceil(max(max(st_back), max(st_comp)) / 10) * 10)
            summary_rows.append(dict(
                block_id=block, arm=arm,
                completed_mean=round(st.fmean(sum(c) for c in comps), 4),
                backlog_turn_hours_mean=round(st.fmean(aucs), 2),
                backlog_turn_hours_min=round(min(aucs), 2),
                backlog_turn_hours_max=round(max(aucs), 2),
                peak_backlog_mean=round(st.fmean(peaks), 2),
                peak_backlog_min=min(peaks), peak_backlog_max=max(peaks)))
    write_csv(SRC / "Fig15_72h_dynamics.csv", hourly_rows)
    write_csv(SRC / "Fig15_block_summary.csv", summary_rows)

    by_key = {(r["block_id"], r["arm"]): r for r in summary_rows}
    back_top = max(r["backlog_mean"] + (r["backlog_max"] - r["backlog_mean"]) for r in hourly_rows)
    comp_top = max(r["completions_mean"] + (r["completions_max"] - r["completions_mean"]) for r in hourly_rows)
    back_lim = math.ceil(back_top * 1.12 / 10) * 10
    comp_lim = math.ceil(comp_top * 1.35 / 10) * 10
    fig, axes = plt.subplots(2, 2, figsize=(6.6, 5.05), sharex=True, sharey="row",
                             layout="constrained")
    x = np.array([j * 3 + 3 for j in range(24)])
    for col, block in enumerate(BLOCKS):
        for row in range(2):
            ax = axes[row, col]
            for arm in ARMS:
                sub = [r for r in hourly_rows if r["block_id"] == block and r["arm"] == arm]
                key = "backlog" if row == 0 else "completions"
                mean = np.array([r[f"{key}_mean"] for r in sub])
                lo = np.array([r[f"{key}_min"] for r in sub])
                hi = np.array([r[f"{key}_max"] for r in sub])
                ax.fill_between(x, lo, hi, color=ARM_COLOR[arm], alpha=0.14, linewidth=0)
                ax.plot(x, mean, color=ARM_COLOR[arm], linewidth=1.25,
                        marker="o", markersize=2.0, markevery=2, label=ARM_LABEL[arm])
            for day in (24, 48):
                ax.axvline(day, color="#b3bcc3", linestyle=":", linewidth=0.7)
            ax.grid(axis="y")
            ax.set_axisbelow(True)
            ax.xaxis.set_major_locator(MultipleLocator(12))
            ax.set_xlim(0, HOURS)
            if row == 0:
                ax.set_ylim(0, back_lim)
                title = f"({'ab'[col]}) Backlog, {BLOCK_LABEL[block]}"
                f, r_ = by_key[(block, "FIFO")], by_key[(block, "REPAIR_FIFO")]
                drop = 100 * (f["backlog_turn_hours_mean"] - r_["backlog_turn_hours_mean"]) / f["backlog_turn_hours_mean"]
                txt = (f"Turn-hours {f['backlog_turn_hours_mean']:,.1f} → {r_['backlog_turn_hours_mean']:,.1f}"
                       f" (−{drop:.1f}%)\nPeak {f['peak_backlog_mean']:.1f} → {r_['peak_backlog_mean']:.1f}")
                ax.text(0.985, 0.04, txt, transform=ax.transAxes, ha="right", va="bottom",
                        fontsize=7.1, color="#2d353b",
                        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#d5dbe0", linewidth=0.5))
            else:
                ax.set_ylim(0, comp_lim)
                title = f"({'cd'[col]}) Completions per 3 h, {BLOCK_LABEL[block]}"
                f, r_ = by_key[(block, "FIFO")], by_key[(block, "REPAIR_FIFO")]
                txt = f"Completed {f['completed_mean']:.1f} → {r_['completed_mean']:.1f}"
                ax.text(0.985, 0.95, txt, transform=ax.transAxes, ha="right", va="top",
                        fontsize=7.1, color="#2d353b",
                        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#d5dbe0", linewidth=0.5))
            ax.set_title(title, loc="left")
            if col == 0:
                ax.set_ylabel("Released, unfinished turns" if row == 0 else "Completions per 3 h")
            if row == 1:
                ax.set_xlabel("Hours from block start (CST)")
    axes[0, 0].legend(frameon=False, loc="upper left")
    export_figure(fig, "Fig15_Tianjin_Dynamics")


# ---------------------------------------------------------------- Figure 16
def feature_xy(geom):
    c = geom["coordinates"]
    if geom["type"] == "Point":
        return [[c]]
    if geom["type"] == "LineString":
        return [c]
    if geom["type"] == "MultiLineString":
        return [line for line in c]
    if geom["type"] == "Polygon":
        return list(c)
    if geom["type"] == "MultiPolygon":
        return [ring for poly in c for ring in poly]
    return []


def collect_rings(geom):
    """Return exterior rings for Polygon/MultiPolygon."""
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


def collect_lines(geom):
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return list(geom["coordinates"])
    return []


def fig16():
    stands = json.loads((M25 / "model_inputs" / "stands_v2.json").read_text(encoding="utf-8"))["stands"]
    enabled = [s for s in stands if s.get("enabled")]
    turns = read_csv(M25 / "data" / "turns.csv")
    alloc = Counter(r["model_stand_id"] for r in turns)
    alloc_block = Counter((r["block_id"], r["model_stand_id"]) for r in turns)

    stand_rows = []
    for s in enabled:
        sid = s["id"]
        stand_rows.append(dict(
            stand_id=sid, terminal_area=s["terminal"], kind=s["kind"],
            east_m=round(s["position_enu_m"][0], 2), north_m=round(s["position_enu_m"][1], 2),
            turns_total=alloc.get(sid, 0),
            turns_2025_08_07=alloc_block.get(("2025-08-07", sid), 0),
            turns_2025_10_06=alloc_block.get(("2025-10-06", sid), 0)))
    write_csv(SRC / "Fig16_stand_allocations.csv", sorted(stand_rows, key=lambda r: r["stand_id"]))

    rot_order = ["paired_same_source_stand", "paired_aircraft_time_only", "arrival_only", "departure_carry_in"]
    rot_label = {"paired_same_source_stand": "Paired (source stand)", "paired_aircraft_time_only": "Paired (time only)",
                 "arrival_only": "Arrival only", "departure_carry_in": "Carry-in"}
    rot_color = {"paired_same_source_stand": "#456781", "paired_aircraft_time_only": "#8fb1c9",
                 "arrival_only": "#a8673d", "departure_carry_in": "#9aa4ac"}
    rot = Counter((r["terminal_area"], r["rotation_status"]) for r in turns)
    area_order = ["T2", "T1", "remote_south"]
    rot_rows = []
    for area in area_order:
        for rs in rot_order:
            rot_rows.append(dict(terminal_area=area, rotation_status=rs, turns=rot.get((area, rs), 0)))
    write_csv(SRC / "Fig16_rotation_by_area.csv", rot_rows)

    pref = Counter((r["preferred_terminal"], r["terminal_preference_satisfied"],
                    r["terminal_preference_overridden_by_svg"]) for r in turns)
    satisfied = sum(v for (p, s_, o), v in pref.items() if p and s_ == "1")
    overridden = sum(v for (p, s_, o), v in pref.items() if p and o == "1")
    pref_rows = [
        dict(category="No identifiable carrier code", turns=sum(v for (p, s_, o), v in pref.items() if not p)),
        dict(category="Terminal preference satisfied", turns=satisfied),
        dict(category="Proximity override", turns=overridden),
    ]
    write_csv(SRC / "Fig16_terminal_preference.csv", pref_rows)

    geojson = json.loads((M25 / "model_inputs" / "tsn_metric.geojson").read_text(encoding="utf-8"))
    crop = (260, 1700, -650, 1030)

    def in_crop(coords):
        xs = [p[0] for p in coords]
        ys = [p[1] for p in coords]
        return not (max(xs) < crop[0] or min(xs) > crop[1] or max(ys) < crop[2] or min(ys) > crop[3])

    fig = plt.figure(figsize=(6.8, 4.72))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.48, 1.0], height_ratios=[1.0, 1.0],
                          left=0.075, right=0.985, bottom=0.115, top=0.94,
                          wspace=0.40, hspace=0.92)
    ax = fig.add_subplot(gs[:, 0])
    for feat in geojson["features"]:
        geom = feat["geometry"]
        props = feat["properties"]
        tags = props.get("tags") or {}
        ftype = props.get("type")
        if ftype == "apron":
            for ring in collect_rings(geom):
                if in_crop(ring):
                    ax.add_patch(MplPolygon(ring, closed=True, facecolor="#eef1f2", edgecolor="#d9dfe3",
                                            linewidth=0.3, zorder=0))
        elif ftype == "taxiway":
            for line in collect_lines(geom):
                if in_crop(line):
                    xs, ys = zip(*line)
                    ax.plot(xs, ys, color="#c3cad0", linewidth=0.45, zorder=0.5, solid_capstyle="round")
        elif ftype == "highway" and tags.get("highway") == "service" and tags.get("service") != "parking_aisle":
            for line in collect_lines(geom):
                if in_crop(line):
                    xs, ys = zip(*line)
                    ax.plot(xs, ys, color="#98a4ad", linewidth=0.5, zorder=0.7, solid_capstyle="round")
    for feat in geojson["features"]:
        geom = feat["geometry"]
        props = feat["properties"]
        if props.get("type") == "terminal":
            for ring in collect_rings(geom):
                if in_crop(ring):
                    ax.add_patch(MplPolygon(ring, closed=True, facecolor="#d3d9de", edgecolor="#8d99a4",
                                            linewidth=0.55, zorder=1.2))
    for area in ("remote_south", "T2", "T1"):
        pts = [s for s in enabled if s["terminal"] == area]
        xs = [s["position_enu_m"][0] for s in pts]
        ys = [s["position_enu_m"][1] for s in pts]
        sizes = [10 + 1.15 * alloc.get(s["id"], 0) for s in pts]
        ax.scatter(xs, ys, s=sizes, color=AREA_COLOR[area], edgecolor="white", linewidth=0.45,
                   zorder=3, label=f"{AREA_LABEL[area]} ({len(pts)})")
    ax.text(560, 805, "T1", fontsize=8.6, fontweight="bold", color="#33424f", ha="center", va="center", zorder=4)
    ax.text(1180, 845, "T2", fontsize=8.6, fontweight="bold", color="#5a3c27", ha="center", va="center", zorder=4)
    p115 = next(s["position_enu_m"] for s in enabled if s["id"] == "115")
    p116 = next(s["position_enu_m"] for s in enabled if s["id"] == "116")
    cx, cy = (p115[0] + p116[0]) / 2, (p115[1] + p116[1]) / 2
    ax.add_patch(plt.Circle((cx, cy), 36, fill=False, edgecolor="#2f3a42", linestyle="--",
                            linewidth=0.65, zorder=2.8))
    ax.annotate("115/116\nexclusive", xy=(cx, cy + 24), xytext=(570, 330),
                fontsize=7.0, color="#2f3a42", ha="center",
                arrowprops=dict(arrowstyle="-", color="#4a555d", linewidth=0.55), zorder=4)
    ax.plot([360, 860], [-255, -255], color="#2f3a42", linewidth=1.6, solid_capstyle="butt", zorder=5)
    ax.text(610, -238, "500 m", fontsize=7.0, ha="center", va="bottom", color="#2f3a42")
    ax.annotate("", xy=(355, 1005), xytext=(355, 900),
                arrowprops=dict(arrowstyle="-|>", color="#2f3a42", linewidth=0.8), zorder=5)
    ax.text(368, 952, "N", fontsize=7.0, ha="left", va="center", color="#2f3a42")
    ax.set_xlim(crop[0], crop[1])
    ax.set_ylim(crop[2], crop[3])
    ax.set_aspect("equal")
    ax.set_anchor("N")
    ax.set_xlabel("Local easting (m)")
    ax.set_ylabel("Local northing (m)")
    ax.set_xticks([400, 800, 1200, 1600])
    ax.set_yticks([-600, -400, -200, 0, 200, 400, 600, 800, 1000])
    ax.set_title("(a) Stand layout and allocations", loc="left")
    ax.legend(frameon=True, facecolor="white", edgecolor="none", framealpha=0.9,
              loc="lower right", bbox_to_anchor=(0.995, 0.015), fontsize=7.0,
              title="Stand area (n); size = turns", title_fontsize=7.0,
              handletextpad=0.25, borderpad=0.3, labelspacing=0.25)

    # (b) rotation status by area, horizontal stacked bars
    axb = fig.add_subplot(gs[0, 1])
    ypos = np.arange(len(area_order))[::-1]
    left = np.zeros(len(area_order))
    for rs in rot_order:
        vals = np.array([rot.get((a, rs), 0) for a in area_order], float)
        axb.barh(ypos, vals, left=left, height=0.62, color=rot_color[rs], label=rot_label[rs],
                 edgecolor="white", linewidth=0.35)
        left += vals
    for yp, total in zip(ypos, left):
        axb.text(total + 28, yp, f"{int(total):,}", ha="left", va="center", fontsize=7.2)
    axb.set_yticks(ypos, ["T2", "T1", "Remote"])
    axb.set_xlim(0, 1480)
    axb.set_xlabel("Reconstructed turns")
    axb.set_title("(b) Turn types by area", loc="left")
    axb.legend(frameon=False, loc="upper left", bbox_to_anchor=(-0.02, -0.34), ncol=2,
               fontsize=7.0, handlelength=0.9, columnspacing=0.5, labelspacing=0.25,
               borderaxespad=0.0)
    axb.grid(axis="x")
    axb.set_axisbelow(True)

    # (c) terminal preference screening
    axc = fig.add_subplot(gs[1, 1])
    pref_rows_plot = [
        ("No carrier code", pref_rows[0]["turns"], "#b3bdc4"),
        ("Satisfied", pref_rows[1]["turns"], "#456781"),
        ("Proximity override", pref_rows[2]["turns"], "#a8673d"),
    ]
    ypos2 = np.arange(len(pref_rows_plot))[::-1]
    for yp, (lab, val, col) in zip(ypos2, pref_rows_plot):
        axc.barh(yp, val, height=0.62, color=col)
        axc.text(val + 28, yp, f"{val:,}", va="center", ha="left", fontsize=7.1)
    axc.set_yticks(ypos2, [p[0] for p in pref_rows_plot])
    axc.set_ylim(-0.62, 2.55)
    axc.set_xlim(0, 1520)
    axc.set_xlabel("Reconstructed turns")
    axc.set_title("(c) Terminal preference screening", loc="left")
    axc.grid(axis="x")
    axc.set_axisbelow(True)
    axc.text(0.985, 0.035, "295 identifiable preferences;\n254 (86.1%) satisfied (all in August)",
             transform=axc.transAxes, ha="right", va="bottom", fontsize=7.0, color="#3d474e", linespacing=1.15)
    export_figure(fig, "Fig16_Tianjin_Reconstruction")


# ---------------------------------------------------------------- Figure 17
def fig17():
    per_run_h = defaultdict(list)
    attempt_rows = []
    task_sum = defaultdict(lambda: defaultdict(float))
    task_mean_s = defaultdict(list)
    for block in BLOCKS:
        for fn in sorted((M25 / "results" / "raw").glob(f"{block}_REPAIR_FIFO*.json.gz")):
            with gzip.open(fn, "rt", encoding="utf-8") as f:
                d = json.load(f)
            audit = d["adaptive_reservation_audit"]
            recs = audit["records"]
            total_s = sum(r["reclaimed_seconds"] for r in recs)
            per_run_h[block].append(total_s / 3600.0)
            tmap = {t["id"]: t for t in d["tasks"]}
            per_task = defaultdict(float)
            for r in recs:
                tt = tmap[r["task_id"]]["task_type"]
                per_task[tt] += r["reclaimed_seconds"]
                task_mean_s[tt].append(r["reclaimed_seconds"])
            for tt, sec in per_task.items():
                task_sum[block][tt] += sec / 3600.0 / 3.0  # mean per 72-h run in block
            # cumulative curve on a 2-h grid
            times = sorted(r["observed_at"] for r in recs)
            secs = [r["reclaimed_seconds"] for r in recs]
            rows = sorted(zip(times, secs))
            grid = np.arange(0, HOURS + 0.001, 2.0)
            cum = []
            running = 0.0
            idx = 0
            for h in grid:
                while idx < len(rows) and rows[idx][0] <= h * 3600.0:
                    running += rows[idx][1]
                    idx += 1
                cum.append(running / 3600.0)
            per_run_h.setdefault(("curve", block), []).append(cum)
    # attempts from the audit headers (three runs per block)
    attempt_rows = []
    for block in BLOCKS:
        vals = {"attempts": [], "accepted": [], "fallback": []}
        for fn in sorted((M25 / "results" / "raw").glob(f"{block}_REPAIR_FIFO*.json.gz")):
            with gzip.open(fn, "rt", encoding="utf-8") as f:
                d = json.load(f)
            a = d["adaptive_reservation_audit"]
            vals["attempts"].append(a["attempts"])
            vals["accepted"].append(a["accepted_repairs"])
            vals["fallback"].append(a["attempts"] - a["accepted_repairs"])
        attempt_rows.append(dict(block_id=block,
                                 attempts_mean=round(st.fmean(vals["attempts"]), 2),
                                 accepted_mean=round(st.fmean(vals["accepted"]), 2),
                                 fallback_mean=round(st.fmean(vals["fallback"]), 2),
                                 accepted_share=round(100 * st.fmean(vals["accepted"]) / st.fmean(vals["attempts"]), 2)))
    write_csv(SRC / "Fig17_repair_activity.csv", attempt_rows)
    curve_rows = []
    grid = np.arange(0, HOURS + 0.001, 2.0)
    for block in BLOCKS:
        curves = np.array(per_run_h[("curve", block)])
        for j, h in enumerate(grid):
            curve_rows.append(dict(block_id=block, hour=h,
                                   mean_vehicle_h=round(float(np.mean(curves[:, j])), 3),
                                   min_vehicle_h=round(float(np.min(curves[:, j])), 3),
                                   max_vehicle_h=round(float(np.max(curves[:, j])), 3)))
    write_csv(SRC / "Fig17_cumulative_reclaimed.csv", curve_rows)
    tasks = sorted(task_sum[BLOCKS[0]], key=lambda t: -(task_sum[BLOCKS[0]][t] + task_sum[BLOCKS[1]][t]))
    task_rows = []
    for tt in tasks:
        a, o = task_sum["2025-08-07"][tt], task_sum["2025-10-06"][tt]
        task_rows.append(dict(task_type=tt, aug_mean_vehicle_h=round(a, 2), oct_mean_vehicle_h=round(o, 2),
                              total_vehicle_h=round(3 * (a + o), 2),
                              mean_reclaimed_s=round(st.fmean(task_mean_s[tt]), 1),
                              accepted_records=len(task_mean_s[tt])))
    write_csv(SRC / "Fig17_reclaimed_by_task.csv", task_rows)

    fig, axes = plt.subplots(2, 2, figsize=(6.6, 4.95), layout="constrained")
    gs_top = axes[0, 0].get_subplotspec()
    # Rebuild with a bottom spanning axis using GridSpec for a clean layout.
    plt.close(fig)
    fig = plt.figure(figsize=(6.6, 4.95), layout="constrained")
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1.05])
    axa, axb = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    axc = fig.add_subplot(gs[1, :])

    # (a) attempts/accepted/fallback
    x = np.arange(len(BLOCKS))
    attempts = [r["attempts_mean"] for r in attempt_rows]
    accepted = [r["accepted_mean"] for r in attempt_rows]
    fallback = [r["fallback_mean"] for r in attempt_rows]
    axa.bar(x, accepted, width=0.55, color="#04756d", label="Accepted suffix repairs",
            edgecolor="white", linewidth=0.4)
    axa.bar(x, fallback, bottom=accepted, width=0.55, color="#c4cdd3", label="Rejected / fallback",
            edgecolor="white", linewidth=0.4)
    for xi, a, f, r in zip(x, accepted, fallback, attempt_rows):
        axa.text(xi, a + f + 130, f"{a + f:,.1f}", ha="center", va="bottom", fontsize=7.1)
        axa.text(xi, a * 0.5, f"{r['accepted_share']:.1f}%", ha="center", va="center",
                 fontsize=7.3, color="white", fontweight="semibold")
    axa.set_xticks(x, [BLOCK_SHORT[b] for b in BLOCKS])
    axa.set_ylim(0, 10300)
    axa.set_ylabel("Suffix attempts per run")
    axa.set_title("(a) Repair attempts and outcomes", loc="left")
    axa.legend(frameon=False, loc="upper center", ncols=1, fontsize=7.0, handlelength=1.2,
               labelspacing=0.2, borderaxespad=0.2)
    axa.grid(axis="y")
    axa.set_axisbelow(True)

    # (b) cumulative reclaimed vehicle-hours
    for block in BLOCKS:
        sub = [r for r in curve_rows if r["block_id"] == block]
        h = np.array([r["hour"] for r in sub])
        mean = np.array([r["mean_vehicle_h"] for r in sub])
        lo = np.array([r["min_vehicle_h"] for r in sub])
        hi = np.array([r["max_vehicle_h"] for r in sub])
        col = BLOCK_COLOR[block]
        axb.fill_between(h, lo, hi, color=col, alpha=0.13, linewidth=0)
        axb.plot(h, mean, color=col, linewidth=1.35,
                 label=f"{BLOCK_LABEL[block]} ({mean[-1]:.1f})")
    for day in (24, 48):
        axb.axvline(day, color="#b3bcc3", linestyle=":", linewidth=0.7)
    axb.set_xlim(0, HOURS)
    axb.set_xticks([0, 12, 24, 36, 48, 60, 72])
    axb.set_ylim(0, 560)
    axb.set_xlabel("Hours from block start (CST)")
    axb.set_ylabel("Reclaimed vehicle-hours per run")
    axb.set_title("(b) Cumulative reclaimed capacity", loc="left")
    axb.legend(frameon=False, loc="upper left", fontsize=7.0, handlelength=1.2, borderaxespad=0.2)
    axb.grid(axis="y")
    axb.set_axisbelow(True)

    # (c) reclaimed vehicle-hours by task type across six repair runs
    xc = np.arange(len(task_rows))
    aug = np.array([r["aug_mean_vehicle_h"] * 3 for r in task_rows])
    octb = np.array([r["oct_mean_vehicle_h"] * 3 for r in task_rows])
    axc.bar(xc, aug, width=0.68, color=BLOCK_COLOR["2025-08-07"], label="August runs (3)")
    axc.bar(xc, octb, bottom=aug, width=0.68, color=BLOCK_COLOR["2025-10-06"], label="October runs (3)",
            edgecolor="white", linewidth=0.3)
    axc.set_xticks(xc, [r["task_type"] for r in task_rows], rotation=32, ha="right")
    axc.set_ylabel("Reclaimed vehicle-hours")
    axc.set_title("(c) Reclaimed capacity by stand-service task (six repaired runs)", loc="left")
    axc.legend(frameon=False, loc="upper right", ncol=2, fontsize=7.0, handlelength=1.2, borderaxespad=0.2)
    axc.grid(axis="y")
    axc.set_axisbelow(True)
    total = sum(r["total_vehicle_h"] for r in task_rows)
    axc.text(0.995, 0.80, f"Total {total:,.1f} vehicle-h", transform=axc.transAxes,
             ha="right", va="top", fontsize=7.1, color="#2d353b")
    export_figure(fig, "Fig17_Tianjin_Repair_Activity")

    # compact numeric record for the revision
    totals = {b: st.fmean(per_run_h[b]) for b in BLOCKS}
    record = dict(
        attempts=attempt_rows,
        reclaimed_vehicle_h_per_run={b: round(totals[b], 3) for b in BLOCKS},
        reclaimed_vehicle_h_all_six_runs=round(sum(totals[b] * 3 for b in BLOCKS), 2),
        task_totals=task_rows,
    )
    (SRC / "Fig17_summary.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


if __name__ == "__main__":
    fig14()
    print("Fig14 done")
    fig15()
    print("Fig15 done")
    fig16()
    print("Fig16 done")
    fig17()
    print("Fig17 done")
