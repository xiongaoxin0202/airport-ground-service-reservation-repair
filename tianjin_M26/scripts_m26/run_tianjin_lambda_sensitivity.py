"""Optional Tianjin reservation-bound sensitivity at lambda = 1.5 and 1.9.

Uses the frozen M25 inputs and simulator without modifying any M25 file. Writes
paired outcomes for the two 72-hour blocks under three shared random keys.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

M25 = Path(__file__).resolve().parents[2] / "后续工作_20261207_M25_天津六日重建"
sys.path.insert(0, str(M25))

from calendar_engine import simulate  # noqa: E402
from run_reconstruction import (  # noqa: E402
    ARMS, BLOCKS, DATA, HORIZON, REPLICATES, SOURCES, digest, load_block, read_csv, read_json, write_csv, write_json,
)

OUT = Path(__file__).resolve().parent / "lambda_sensitivity"
LAMBDAS = (1.5, 1.9)


def run_one(lam, block, arm, replicate):
    schedule, movements = load_block(block)
    weather = read_json(SOURCES / "weather_blocks.json")[block]
    config = dict(horizon_seconds=HORIZON, seed=BLOCKS[block] + 10 * replicate, lambda_bound=lam,
                  stand_inventory=read_csv(DATA / "historical_stands.csv"), weather=weather)
    started = time.perf_counter()
    result = simulate(schedule, config, repair=arm == "REPAIR_FIFO")
    runtime = time.perf_counter() - started
    audit = result["independent_audit"]
    if not audit["passed"]:
        raise ValueError(f"Independent audit failed for {lam} {block} {arm} {replicate}")
    state = result["final_state"]["flights"]
    model = {r["id"]: r for r in result["flights"]}
    if set(state) != {r["id"] for r in schedule} or set(model) != set(state):
        raise ValueError("Simulator changed loaded turn population")
    rows = []
    for row in schedule:
        identity = row["id"]
        status = state[identity]
        flight = model[identity]
        if (flight["stand_id"], flight["arrival"], flight["deadline"], flight["departure_release_s"]) != (
                row["model_stand_id"], row["arrival"], row["deadline"], row["departure_release_s"]):
            raise ValueError(f"Placement or release changed for {identity}")
        finish = status["departure"]
        minutes = max(0.0, (finish if finish is not None else HORIZON) - row["deadline"]) / 60.0
        rows.append((finish, minutes))
    complete = sum(f is not None for f, _ in rows)
    total_minutes = sum(m for _, m in rows)
    diag = result["diagnostics"]
    repair = result["adaptive_reservation_audit"]
    if complete != diag["completed_flights"]:
        raise ValueError("Completion count disagrees with diagnostics")
    summary = dict(
        lambda_bound=lam, block_id=block, arm=arm, replicate=replicate,
        seed=config["seed"], modeled_turns=len(schedule),
        completed=complete, incomplete_at_horizon=len(schedule) - complete,
        completion_rate=complete / len(schedule),
        JH_min=total_minutes / len(schedule),
        completed_mean_delay_min=(sum(m for f, m in rows if f is not None) / complete) if complete else None,
        repair_attempts=repair["attempts"], repairs_accepted=repair["accepted_repairs"],
        intervals=diag["accepted_resource_intervals"], runtime_s=runtime,
        input_sha256=digest({"schedule": schedule, "config": config}),
        placement_sha256=digest(sorted((r["id"], r["stand_id"], r["aircraft_type"])
                                       for r in result["flights"])),
        work_sha256=digest(sorted((t["id"], t["base_duration"], t["reservation_duration"]) for t in result["tasks"])),
        audit_passed=audit["passed"],
    )
    return summary


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = [(lam, block, arm, rep) for lam in LAMBDAS for rep in REPLICATES for block in BLOCKS for arm in ARMS]
    rows = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(run_one, *t): t for t in tasks}
        for fut in as_completed(futures):
            row = fut.result()
            rows.append(row)
            print(f"lambda={row['lambda_bound']} {row['block_id']} {row['arm']} R{row['replicate']}: "
                  f"{row['completed']}/{row['modeled_turns']} complete, JH={row['JH_min']:.3f}, "
                  f"audit={row['audit_passed']}", flush=True)
    rows.sort(key=lambda r: (r["lambda_bound"], r["block_id"], r["arm"], r["replicate"]))
    write_csv(OUT / "lambda_rows.csv", rows)
    # paired deltas
    by = {(r["lambda_bound"], r["block_id"], r["replicate"], r["arm"]): r for r in rows}
    deltas = []
    for lam in LAMBDAS:
        for rep in REPLICATES:
            for block in BLOCKS:
                fifo = by[(lam, block, rep, "FIFO")]
                repair = by[(lam, block, rep, "REPAIR_FIFO")]
                for key in ("input_sha256", "placement_sha256", "work_sha256", "seed", "modeled_turns"):
                    if fifo[key] != repair[key]:
                        raise ValueError(f"Shared input mismatch for {key} at {lam} {block} R{rep}")
                deltas.append(dict(lambda_bound=lam, block_id=block, replicate=rep, modeled_turns=fifo["modeled_turns"],
                                   fifo_completed=fifo["completed"], repair_completed=repair["completed"],
                                   delta_completed=repair["completed"] - fifo["completed"],
                                   fifo_JH_min=fifo["JH_min"], repair_JH_min=repair["JH_min"],
                                   delta_JH_min=repair["JH_min"] - fifo["JH_min"],
                                   fifo_delay_min=fifo["completed_mean_delay_min"],
                                   repair_delay_min=repair["completed_mean_delay_min"],
                                   delta_delay_min=(None if fifo["completed_mean_delay_min"] is None
                                                    or repair["completed_mean_delay_min"] is None
                                                    else repair["completed_mean_delay_min"] - fifo["completed_mean_delay_min"])))
    write_csv(OUT / "lambda_paired.csv", deltas)
    summary = {}
    for lam in LAMBDAS:
        summary[str(lam)] = {}
        for block in BLOCKS:
            sub = [d for d in deltas if d["lambda_bound"] == lam and d["block_id"] == block]
            summary[str(lam)][block] = {
                "delta_completed_mean": sum(d["delta_completed"] for d in sub) / len(sub),
                "delta_completed_min": min(d["delta_completed"] for d in sub),
                "delta_completed_max": max(d["delta_completed"] for d in sub),
                "fifo_completed_mean": sum(d["fifo_completed"] for d in sub) / len(sub),
                "repair_completed_mean": sum(d["repair_completed"] for d in sub) / len(sub),
                "delta_JH_mean": sum(d["delta_JH_min"] for d in sub) / len(sub),
                "delta_JH_min": min(d["delta_JH_min"] for d in sub),
                "delta_JH_max": max(d["delta_JH_min"] for d in sub),
                "fifo_JH_mean": sum(d["fifo_JH_min"] for d in sub) / len(sub),
                "repair_JH_mean": sum(d["repair_JH_min"] for d in sub) / len(sub),
                "runs": len(sub) * 2,
            }
    write_json(OUT / "lambda_summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
