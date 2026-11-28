"""Seed-bundle reanalysis for the M20 manuscript and supplement."""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results_M20"
BOOTSTRAP_SEED = 20261030
DRAWS = 20000


def read_csv(path):
    with open(path, encoding="utf8") as handle:
        rows = list(csv.DictReader(handle))
    text_fields = {"file", "stage", "method", "policy", "condition", "id", "study", "variant"}
    for row in rows:
        for key, value in list(row.items()):
            if key in text_fields:
                continue
            if value == "":
                row[key] = None
            else:
                try:
                    row[key] = float(value)
                except ValueError:
                    pass
    return rows


def bootstrap_mean(values, draws=DRAWS, seed=BOOTSTRAP_SEED):
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    index = rng.integers(0, len(values), size=(draws, len(values)))
    means = values[index].mean(axis=1)
    return dict(mean=float(values.mean()), lo=float(np.percentile(means, 2.5)),
                hi=float(np.percentile(means, 97.5)), n=len(values))


def seed_means(rows, metric, method=None, extra_filter=None):
    grouped = defaultdict(list)
    for row in rows:
        if method is not None and row["method"] != method:
            continue
        if extra_filter is not None and not extra_filter(row):
            continue
        if row.get(metric) is not None:
            grouped[row["seed"]].append(row[metric])
    return {seed: float(np.mean(values)) for seed, values in grouped.items()}


def summarise(rows, metric, method):
    values = seed_means(rows, metric, method)
    return bootstrap_mean(list(values.values()))


def pair(rows, metric, left, right, filter_left=None, filter_right=None):
    a = seed_means(rows, metric, left, filter_left)
    b = seed_means(rows, metric, right, filter_right)
    seeds = sorted(set(a) & set(b))
    diffs = [b[seed] - a[seed] for seed in seeds]
    interval = bootstrap_mean(diffs)
    return {**interval, "diffs": diffs, "seeds": seeds,
            "positive": sum(value > 0 for value in diffs),
            "negative": sum(value < 0 for value in diffs),
            "tied": sum(value == 0 for value in diffs)}


def signflip(diffs):
    values = np.asarray(diffs, dtype=float)
    observed = abs(values.sum())
    n = len(values)
    if (values > 0).all() or (values < 0).all():
        return 2.0 / (2 ** n)
    count = 0
    for mask in range(2 ** n):
        signs = np.array([1 if (mask >> i) & 1 else -1 for i in range(n)])
        if abs((values * signs).sum()) >= observed - 1e-12:
            count += 1
    return count / (2 ** n)


def holm(pvalues):
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    m = len(pvalues)
    adjusted = [None] * m
    running = 0.0
    for rank, index in enumerate(order):
        value = min(1.0, (m - rank) * pvalues[index])
        running = max(running, value)
        adjusted[index] = running
    return adjusted


def old_study(rows):
    main = [row for row in rows if row["stage"] == "main"]
    methods = ["FIFO", "EDD", "CRITICAL", "NEAREST", "PORTFOLIO", "RANDOM_INSERT",
               "BEAM_INSERT", "BEAM_WIDTH_1", "BEAM_WIDTH_8", "REPAIR_FIFO"]
    metrics = ["JH_h6", "completed_h6", "completed_mean_delay_h6", "dist_m",
               "dist_per_completed_km", "censor_share_h6", "tasks"]
    summaries = {method: {metric: summarise(main, metric, method) for metric in metrics} for method in methods}
    primary = {}
    for metric in metrics:
        contrast = pair(main, metric, "FIFO", "REPAIR_FIFO")
        contrast["p_signflip"] = signflip(contrast["diffs"])
        primary[metric] = contrast
    secondary = []
    for method in methods:
        if method in ("FIFO", "REPAIR_FIFO"):
            continue
        contrast = pair(main, "JH_h6", method, "REPAIR_FIFO")
        contrast["comparator"] = method
        contrast["p_signflip"] = signflip(contrast["diffs"])
        secondary.append(contrast)
    adjusted = holm([item["p_signflip"] for item in secondary])
    for item, value in zip(secondary, adjusted):
        item["p_holm"] = value
    horizon = {}
    for tag in ("h3", "h4", "h6", "h8"):
        horizon[tag] = dict(
            JH=dict(FIFO=summarise(main, f"JH_{tag}", "FIFO"), REPAIR=summarise(main, f"JH_{tag}", "REPAIR_FIFO")),
            completed=dict(FIFO=summarise(main, f"completed_{tag}", "FIFO"), REPAIR=summarise(main, f"completed_{tag}", "REPAIR_FIFO")),
            completed_delay=dict(FIFO=summarise(main, f"completed_mean_delay_{tag}", "FIFO"),
                                 REPAIR=summarise(main, f"completed_mean_delay_{tag}", "REPAIR_FIFO")),
            pair_JH=pair(main, f"JH_{tag}", "FIFO", "REPAIR_FIFO"),
            pair_completed=pair(main, f"completed_{tag}", "FIFO", "REPAIR_FIFO"),
            pair_completed_delay=pair(main, f"completed_mean_delay_{tag}", "FIFO", "REPAIR_FIFO"))
    decomposition = []
    for method in ("FIFO", "REPAIR_FIFO"):
        completed = [row["completed_mean_delay_h6"] * row["completed_h6"] / 8
                     for row in main if row["method"] == method and row["completed_mean_delay_h6"] is not None]
        censored = [row["censor_total_delay_h6"] / 8 for row in main if row["method"] == method]
        decomposition.append(dict(method=method, completed_component=float(np.mean(completed)),
                                  censor_component=float(np.mean(censored)),
                                  total=float(np.mean(completed) + np.mean(censored))))
    repair = [row for row in main if row["method"] == "REPAIR_FIFO"]
    diagnostics = dict(runs=len(repair), attempts=sum(row["repair_attempts"] for row in repair),
                       accepted=sum(row["repair_accepted"] for row in repair),
                       reclaimed_s=sum(row["reclaimed_s"] for row in repair),
                       ceil_jumps=sum(row["repair_ceil_jumps"] for row in repair),
                       acceptance_rate=sum(row["repair_accepted"] for row in repair) / sum(row["repair_attempts"] for row in repair))
    cells = []
    for fleet in (1, 2):
        for condition in ("nominal", "stress"):
            sub = [row for row in main if row["fleet"] == fleet and row["condition"] == condition]
            cells.append(dict(fleet=fleet, condition=condition,
                              pair_JH=pair(sub, "JH_h6", "FIFO", "REPAIR_FIFO"),
                              pair_completed=pair(sub, "completed_h6", "FIFO", "REPAIR_FIFO"),
                              pair_completed_delay=pair(sub, "completed_mean_delay_h6", "FIFO", "REPAIR_FIFO")))
    return dict(summaries=summaries, primary=primary, secondary=secondary, horizon=horizon,
                decomposition=decomposition, diagnostics=diagnostics, cells=cells)


def transfer_study(rows):
    extension = [row for row in rows if row["stage"] == "extension"]
    output = {}
    for rule in ("EDD", "NEAREST"):
        static = rule
        repaired = "REPAIR_" + rule
        output[rule] = dict(
            static_JH=summarise(extension, "JH_h6", static),
            repair_JH=summarise(extension, "JH_h6", repaired),
            static_completed=summarise(extension, "completed_h6", static),
            repair_completed=summarise(extension, "completed_h6", repaired),
            pair_JH=pair(extension, "JH_h6", static, repaired),
            pair_completed=pair(extension, "completed_h6", static, repaired),
            pair_distance=pair(extension, "dist_m", static, repaired),
            pair_distance_per=pair(extension, "dist_per_completed_km", static, repaired))
    return output


def slack_study(rows):
    output = []
    for level in sorted({row["level"] for row in rows}):
        sub = [row for row in rows if row["level"] == level]
        output.append(dict(level=level,
                           static_JH=summarise(sub, "JH_h6", "FIFO"),
                           repair_JH=summarise(sub, "JH_h6", "REPAIR_FIFO"),
                           static_completed=summarise(sub, "completed_h6", "FIFO"),
                           repair_completed=summarise(sub, "completed_h6", "REPAIR_FIFO"),
                           pair_JH=pair(sub, "JH_h6", "FIFO", "REPAIR_FIFO"),
                           pair_completed=pair(sub, "completed_h6", "FIFO", "REPAIR_FIFO"),
                           pair_completed_delay=pair(sub, "completed_mean_delay_h6", "FIFO", "REPAIR_FIFO"),
                           reservation_equals_realized=sum(row["reservation_equals_realized"] for row in sub),
                           task_rows=sum(row["tasks"] for row in sub)))
    return output


def boundary_study(rows):
    output = []
    for level in sorted({row["level"] for row in rows}):
        sub = [row for row in rows if row["level"] == level]
        output.append(dict(level=level,
                           static_JH=summarise(sub, "JH_h6", "FIFO"),
                           repair_JH=summarise(sub, "JH_h6", "REPAIR_FIFO"),
                           pair_JH=pair(sub, "JH_h6", "FIFO", "REPAIR_FIFO"),
                           pair_completed=pair(sub, "completed_h6", "FIFO", "REPAIR_FIFO")))
    return output


def exogenous_study(rows):
    return dict(calls=sum(row["dual_key_calls"] for row in rows),
                disagreements=sum(row["dual_key_disagreements"] for row in rows),
                disagreement_rate=sum(row["dual_key_disagreements"] for row in rows) / sum(row["dual_key_calls"] for row in rows),
                static_JH=summarise(rows, "JH_h6", "FIFO"),
                repair_JH=summarise(rows, "JH_h6", "REPAIR_FIFO"),
                pair_JH=pair(rows, "JH_h6", "FIFO", "REPAIR_FIFO"),
                pair_completed=pair(rows, "completed_h6", "FIFO", "REPAIR_FIFO"))


def attribution_study(full_rows, variant_rows):
    full = [row for row in full_rows if row["level"] == 1.7]
    output = {}
    for variant in ("crew_hold", "zone_hold"):
        variants = []
        for row in variant_rows:
            if row["variant"] != variant:
                continue
            item = dict(row)
            item["method"] = variant.upper()
            variants.append(item)
        combined = full + variants
        output[variant] = dict(
            versus_static_JH=pair(combined, "JH_h6", "FIFO", variant.upper()),
            versus_static_completed=pair(combined, "completed_h6", "FIFO", variant.upper()),
            versus_full_JH=pair(combined, "JH_h6", variant.upper(), "REPAIR_FIFO"),
            versus_full_completed=pair(combined, "completed_h6", variant.upper(), "REPAIR_FIFO"))
    return output


def horizon_study(rows, retained_rows):
    main = [row for row in retained_rows if row["stage"] == "main"]
    output = dict(
        static_h6=summarise(rows, "JH_h6", "FIFO"), repair_h6=summarise(rows, "JH_h6", "REPAIR_FIFO"),
        static_h8=summarise(rows, "JH_h8", "FIFO"), repair_h8=summarise(rows, "JH_h8", "REPAIR_FIFO"),
        static_completed_h8=summarise(rows, "completed_h8", "FIFO"),
        repair_completed_h8=summarise(rows, "completed_h8", "REPAIR_FIFO"),
        pair_h6_JH=pair(rows, "JH_h6", "FIFO", "REPAIR_FIFO"),
        pair_h8_JH=pair(rows, "JH_h8", "FIFO", "REPAIR_FIFO"),
        pair_h8_completed=pair(rows, "completed_h8", "FIFO", "REPAIR_FIFO"),
        pair_h8_delay=pair(rows, "completed_mean_delay_h8", "FIFO", "REPAIR_FIFO"),
        retained_static_h6=summarise(main, "JH_h6", "FIFO"),
        retained_repair_h6=summarise(main, "JH_h6", "REPAIR_FIFO"))
    return output


def cost_study(path):
    if not path.exists():
        return None
    rows = read_csv(path)
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[(row["seed"], row["fleet"], row["condition"])][row["method"]].append(row)
    ratios, loops, builds, audits, totals = [], [], [], [], []
    repeats = []
    for pair_rows in grouped.values():
        if "FIFO" not in pair_rows or "REPAIR_FIFO" not in pair_rows:
            continue
        static_rows, repair_rows = pair_rows["FIFO"], pair_rows["REPAIR_FIFO"]
        repeats.append(len(static_rows))
        static = {key: float(np.median([row[key] for row in static_rows]))
                  for key in ("build_s", "loop_s", "audit_s", "total_s")}
        repair = {key: float(np.median([row[key] for row in repair_rows]))
                  for key in ("build_s", "loop_s", "audit_s", "total_s")}
        ratios.append(repair["total_s"] / static["total_s"])
        loops.append((static["loop_s"], repair["loop_s"]))
        builds.append((static["build_s"], repair["build_s"]))
        audits.append((static["audit_s"], repair["audit_s"]))
        totals.append((static["total_s"], repair["total_s"]))
    ratios = np.asarray(ratios)
    return dict(pairs=len(ratios), repeats=int(np.median(repeats)), median_ratio=float(np.median(ratios)),
                q1_ratio=float(np.percentile(ratios, 25)), q3_ratio=float(np.percentile(ratios, 75)),
                min_ratio=float(ratios.min()), max_ratio=float(ratios.max()),
                static_loop=float(np.median([x[0] for x in loops])),
                repair_loop=float(np.median([x[1] for x in loops])),
                static_build=float(np.median([x[0] for x in builds])),
                repair_build=float(np.median([x[1] for x in builds])),
                static_audit=float(np.median([x[0] for x in audits])),
                repair_audit=float(np.median([x[1] for x in audits])),
                static_total=float(np.median([x[0] for x in totals])),
                repair_total=float(np.median([x[1] for x in totals])))


def main():
    retained = read_csv(ROOT / "retained_run_metrics.csv")
    output = dict(old=old_study(retained), transfer=transfer_study(retained))
    for name, file, function in [
        ("slack_policy_bound", "rows_B.csv", slack_study),
        ("boundary_policy_bound", "rows_E.csv", boundary_study),
        ("exogenous_longest_path", "rows_D.csv", exogenous_study),
        ("horizon8_continuation", "rows_H.csv", lambda rows: horizon_study(rows, retained)),
    ]:
        path = RESULTS / file
        if path.exists():
            output[name] = function(read_csv(path))
    full_path, variant_path = RESULTS / "rows_B.csv", RESULTS / "rows_G.csv"
    if full_path.exists() and variant_path.exists():
        output["attribution"] = attribution_study(read_csv(full_path), read_csv(variant_path))
    output["cost_single_process"] = cost_study(RESULTS / "rows_F_M20.csv")
    output["inferential_families"] = [
        dict(study="retained main", role="confirmatory primary", endpoints="JH_h6; completed_h6; completed_mean_delay_h6",
             adjustment="none; paired seed-bundle intervals and sign-flip p"),
        dict(study="retained secondary", role="confirmatory secondary family", endpoints="eight non-FIFO JH_h6 contrasts",
             adjustment="Holm within eight contrasts"),
        dict(study="policy-bound, boundary, key, attribution, horizon, transfer, cost", role="exploratory/sensitivity",
             endpoints="all reported contrasts", adjustment="none; paired seed-bundle intervals"),
    ]
    (ROOT / "analysis_M20.json").write_text(json.dumps(output, indent=2), encoding="utf8")
    print(json.dumps({key: list(value) if isinstance(value, dict) else type(value).__name__
                      for key, value in output.items()}, indent=2))
    print("wrote", ROOT / "analysis_M20.json")


if __name__ == "__main__":
    main()
