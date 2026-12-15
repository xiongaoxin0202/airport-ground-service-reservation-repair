"""Verify the matched M25 runs and export the manuscript tables and figure."""
from __future__ import annotations

import argparse
import math
import statistics
from collections import defaultdict
from pathlib import Path

from run_reconstruction import ARMS, BLOCKS, DATA, ROOT, file_hash, read_csv, read_json, write_csv, write_json


KEYS = ("completed", "incomplete_at_horizon", "completion_rate", "JH_min", "completed_mean_delay_min",
        "completed_tasks", "trips", "events", "peak_stand_waiting", "interval_count", "repair_attempts",
        "repairs_accepted", "repair_fallbacks", "reclaimed_vehicle_s", "simulation_s")
CONTRASTS = ("completed", "incomplete_at_horizon", "JH_min", "completed_mean_delay_min", "completed_tasks", "trips")
SCOPE = ("Author-provided movement demand in two 2025 windows, replayed through a documented stand and service "
         "reconstruction on public mapped stand and road resources. Calendar verification with modeled operations.")


def distribution(values):
    numeric = [v for v in values if v is not None]
    return dict(mean=statistics.fmean(numeric), min=min(numeric), max=max(numeric)) if numeric else None


def verify_run(directory, path, expected_by_date):
    record = read_json(path)
    row, days = record["summary"], record["days"]
    audit = read_json(directory / "audit" / path.name)
    raw = directory / "raw" / (path.stem + ".json.gz")
    if not audit["passed"] or audit["issue_count"] or not row["all_calendar_checks_passed"]:
        raise ValueError(f"Independent calendar audit failed in {path.name}")
    if raw.stat().st_size != row["raw_bytes"] or file_hash(raw) != row["raw_sha256"]:
        raise ValueError(f"The retained event/calendar export failed its hash check in {path.name}")
    turns = read_csv(directory / "turns" / (path.stem + ".csv"))
    observed_loss = sum(float(r["JH_contribution_min"]) for r in turns) / len(turns)
    if (len(turns) != row["modeled_turns"] or len({r["turn_id"] for r in turns}) != len(turns)
            or sum(bool(r["stand_service_exit_s"]) for r in turns) != row["completed"]
            or not math.isclose(observed_loss, row["JH_min"], rel_tol=1e-11)):
        raise ValueError(f"Turn-level counts or J_H disagree in {path.name}")
    previous_backlog = 0
    for day in days:
        if ((day["inbound"], day["outbound"]) != expected_by_date[day["date"]]
                or previous_backlog + day["modeled_turns_released"] - day["completed"] != day["backlog_at_day_end"]):
            raise ValueError(f"Daily demand or queue balance changed in {path.name}")
        previous_backlog = day["backlog_at_day_end"]
    if previous_backlog != row["incomplete_at_horizon"]:
        raise ValueError(f"Final backlog differs from censoring count in {path.name}")
    return row, days


def summarize(directory):
    movements = read_csv(DATA / "movements.csv")
    expected_by_date = {d: (sum(r["date"] == d and r["direction"] == "arrival" for r in movements),
                            sum(r["date"] == d and r["direction"] == "departure" for r in movements))
                        for d in sorted({r["date"] for r in movements})}
    if [sum(v) for v in expected_by_date.values()] != [404, 428, 428, 428, 423, 428]:
        raise ValueError("Source demand does not match all six recorded dates")
    pairs = defaultdict(dict)
    days_all = []
    for path in sorted((directory / "rows").glob("*.json")):
        row, days = verify_run(directory, path, expected_by_date)
        group = pairs[(row["block_id"], row["replicate"])]
        if row["arm"] in group:
            raise ValueError(f"Duplicate arm in {path.name}")
        group[row["arm"]] = row
        days_all.extend(days)
    repeats = sorted({rep for _, rep in pairs})
    if not repeats or {(block, rep) for block in BLOCKS for rep in repeats} != set(pairs):
        raise ValueError("Every seed must appear in both date blocks")
    deltas = []
    for (block, rep), arms in sorted(pairs.items()):
        if tuple(sorted(arms)) != ARMS:
            raise ValueError(f"Missing matched arm in {block}, replicate {rep}")
        fifo, repair = (arms[a] for a in ARMS)
        for key in ("seed", "input_sha256", "realized_work_sha256", "placement_sha256", "weather_slowed_turns"):
            if fifo[key] != repair[key]:
                raise ValueError(f"The two arms differ on the required shared input {key}")
        delta = dict(block_id=block, replicate=rep, seed=fifo["seed"], movements=fifo["movements"],
                     modeled_turns=fifo["modeled_turns"])
        for key in CONTRASTS:
            for code, run in (("fifo", fifo), ("repair", repair)):
                delta[code + "_" + key] = run[key]
            delta["difference_" + key] = repair[key] - fifo[key]
        deltas.append(delta)

    blocks = {}
    flattened = []
    for block in BLOCKS:
        baseline = pairs[(block, repeats[0])][ARMS[0]]
        block_summary = {key: baseline[key] for key in ("movements", "inbound", "outbound", "modeled_turns", "model_stands",
                                                       "used_stands", "gse", "crews", "weather_slowed_turns", "weather_unobserved_turns")}
        block_summary["arms"] = {}
        for arm in ARMS:
            stats = {key: distribution([pairs[(block, i)][arm][key] for i in repeats]) for key in KEYS}
            block_summary["arms"][arm] = stats
            flattened.append(dict(block_id=block, arm=arm, modeled_turns=baseline["modeled_turns"],
                                  **{f"{key}_{q}": stats[key][q] for key in KEYS for q in ("mean", "min", "max")}))
        block_summary["paired_differences"] = {
            key: distribution([d["difference_" + key] for d in deltas if d["block_id"] == block]) for key in CONTRASTS}
        blocks[block] = block_summary

    pooled = {}
    for arm in ARMS:
        n = sum(b["modeled_turns"] for b in blocks.values())
        runs = [b["arms"][arm] for b in blocks.values()]
        complete = sum(run["completed"]["mean"] for run in runs)
        pooled[arm] = dict(completed=complete, incomplete_at_horizon=n - complete, completion_rate=complete / n,
                           completed_per_h=complete / 144,
                           JH_min=sum(b["arms"][arm]["JH_min"]["mean"] * b["modeled_turns"] for b in blocks.values()) / n,
                           repair_attempts=sum(run["repair_attempts"]["mean"] for run in runs),
                           repairs_accepted=sum(run["repairs_accepted"]["mean"] for run in runs),
                           reclaimed_vehicle_s=sum(run["reclaimed_vehicle_s"]["mean"] for run in runs))
    summary = dict(scope=SCOPE, observed_movements=len(movements), modeled_turns=sum(b["modeled_turns"] for b in blocks.values()),
                   dates={key: dict(inbound=v[0], outbound=v[1], total=sum(v)) for key, v in expected_by_date.items()},
                   by_block=blocks, pooled_means=pooled, seed_pairs=deltas,
                   verification=dict(all_runs_passed=True, runs=2 * len(pairs), matched_pairs=len(pairs),
                                     repeats_per_block=len(repeats), raw_hash_verified=True, daily_balance_verified=True,
                                     contrast_scope="Policy pairs share the same workload and placement. Seeds share the same two field-demand windows."))
    write_csv(directory / "paired.csv", deltas)
    write_csv(directory / "block_summary.csv", flattened)
    write_csv(directory / "daily.csv", sorted(days_all, key=lambda r: (r["date"], r["arm"], r["replicate"])))
    write_json(directory / "summary.json", summary)
    return summary, days_all


def figure(directory, summary, days):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    date_keys = list(summary["dates"])
    positions = (0, 1, 2, 3.65, 4.65, 5.65)
    labels = ("7 Aug", "8 Aug", "9 Aug", "6 Oct", "7 Oct", "8 Oct")
    fig, axes = plt.subplots(3, 1, figsize=(8.25, 6.15), sharex=True, layout="constrained")
    arrivals = [summary["dates"][d]["inbound"] for d in date_keys]
    departures = [summary["dates"][d]["outbound"] for d in date_keys]
    axes[0].bar(positions, arrivals, width=.61, color="#456781", label="Arrivals")
    axes[0].bar(positions, departures, width=.61, bottom=arrivals, color="#a8673d", label="Departures")
    for x, a, b in zip(positions, arrivals, departures):
        axes[0].text(x, a + b + 12, str(a + b), ha="center", va="bottom", fontsize=8)
    axes[0].set_ylim(0, 515)
    axes[0].set_title("(a) Observed flight movements", loc="left", fontweight="semibold", fontsize=10)
    axes[0].set_ylabel("Movements")
    axes[0].legend(frameon=False, ncols=2, loc="upper right", bbox_to_anchor=(1.0, 1.145),
                   borderaxespad=0, fontsize=8)
    for ax, key, title in zip(axes[1:], ("completed", "backlog_at_day_end"),
                              ("(b) Modeled stand-service completions", "(c) Modeled end-of-day backlog")):
        for method, offset, color, name in (("FIFO", -.15, "#5b6770", "FIFO"),
                                             ("REPAIR_FIFO", .15, "#04756d", "Completion repair")):
            stats = [distribution([r[key] for r in days if r["arm"] == method and r["date"] == d]) for d in date_keys]
            values = [s["mean"] for s in stats]
            lower = [s["mean"] - s["min"] for s in stats]
            upper = [s["max"] - s["mean"] for s in stats]
            ax.bar([x + offset for x in positions], values, width=.27, color=color, label=name,
                   yerr=[lower, upper], error_kw=dict(elinewidth=.7, capsize=2, ecolor="#3a434a"))
        ax.set_title(title, loc="left", fontweight="semibold", fontsize=10)
        ax.set_ylabel("Proxy turns")
    axes[1].legend(frameon=False, ncols=2, loc="upper right", bbox_to_anchor=(1.0, 1.145),
                   borderaxespad=0, fontsize=8)
    for ax in axes:
        ax.axvline(2.825, color="#9da7af", linestyle="--", linewidth=.7)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
        ax.grid(axis="y", color="#e5e9ec", linewidth=.5)
        ax.set_axisbelow(True)
    axes[-1].set_xticks(positions, labels)
    axes[-1].set_xlabel("Date in 2025 (China Standard Time)")
    path = directory / "figures"
    path.mkdir(exist_ok=True)
    for ext in ("pdf", "png", "svg"):
        fig.savefig(path / f"Fig14_Tianjin_Workload.{ext}", dpi=360)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    options = parser.parse_args()
    summary, days = summarize(options.out)
    figure(options.out, summary, days)
    print(f"Verified {summary['verification']['runs']} runs and wrote the paired summary and Fig. 14.")
