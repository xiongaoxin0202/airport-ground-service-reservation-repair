"""Run matched FIFO and completion repair for both reconstructed Tianjin blocks."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import platform
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

from calendar_engine import simulate


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SOURCES = ROOT / "public_sources"
DAY = 86400
HORIZON = 3 * DAY
BLOCKS = {"2025-08-07": 2026120701, "2025-10-06": 2026120702}
ARMS = ("FIFO", "REPAIR_FIFO")
REPLICATES = (0, 1, 2)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def write_raw(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=3, mtime=0) as zipped:
            with io.TextIOWrapper(zipped, encoding="utf-8") as output:
                json.dump(result, output, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    temp.replace(path)


def load_block(block_id):
    movements = [r for r in read_csv(DATA / "movements.csv") if r["block_id"] == block_id]
    schedule = []
    for row in read_csv(DATA / "turns.csv"):
        if row["block_id"] != block_id:
            continue
        turn = dict(row, id=row["turn_id"], arrival=float(row["work_release_s"]), deadline=float(row["proxy_due_s"]))
        for field in ("arrival_release_s", "departure_release_s"):
            turn[field] = float(row[field]) if row[field] else None
        schedule.append(turn)
    expected = Counter(row["movement_id"] for row in movements)
    represented = Counter(mid for row in schedule for mid in
                          (row["arrival_movement_id"], row["departure_movement_id"]) if mid)
    if expected != represented or max(represented.values(), default=0) != 1:
        raise ValueError(f"{block_id} failed exact movement coverage")
    if len(schedule) != len({r["id"] for r in schedule}):
        raise ValueError(f"{block_id} has duplicate simulated turn IDs")
    return schedule, movements


def ends_before(t, cutoff, allow_boundary):
    return t is not None and (t < cutoff or (allow_boundary and t == cutoff))


def measure(result, schedule, movements, block, arm, replicate):
    state = result["final_state"]["flights"]
    model = {r["id"]: r for r in result["flights"]}
    expected = {r["id"] for r in schedule}
    if set(state) != expected or set(model) != expected:
        raise ValueError("The simulator changed the loaded population")
    turns = []
    for row in schedule:
        identity = row["id"]
        status = state[identity]
        flight = model[identity]
        if (flight["stand_id"], flight["arrival"], flight["deadline"], flight["departure_release_s"]) != (
                row["model_stand_id"], row["arrival"], row["deadline"], row["departure_release_s"]):
            raise ValueError(f"The model changed the placement, release or target of {identity}")
        finish = status["departure"]
        if finish is not None and finish > HORIZON:
            raise ValueError("Completion was recorded beyond the evaluation window")
        minutes = max(0.0, (finish if finish is not None else HORIZON) - row["deadline"]) / 60
        turns.append(dict(turn_id=identity, carrier_code=row["carrier_code"], carrier_source=row["carrier_source"],
                          rotation_status=row["rotation_status"], source_aircraft_code=row["aircraft_code"],
                          model_aircraft_type=flight["aircraft_type"], model_stand_id=flight["stand_id"],
                          terminal_area=row["terminal_area"], source_stand_node=row["source_stand_node"],
                          arrival_movement_id=row["arrival_movement_id"], departure_movement_id=row["departure_movement_id"],
                          work_release_s=row["arrival"], departure_release_s=row["departure_release_s"], proxy_due_s=row["deadline"],
                          on_block_s=status["on_block"], stand_service_exit_s=finish, final_status=status["status"],
                          JH_contribution_min=minutes, visibility_m=flight["metar_visibility_m"], speed_factor=flight["speed_factor"]))
    complete = [r for r in turns if r["stand_service_exit_s"] is not None]
    unfinished = [r for r in turns if r["stand_service_exit_s"] is None]
    total_delay = sum(r["JH_contribution_min"] for r in complete)
    total_censor = sum(r["JH_contribution_min"] for r in unfinished)
    diag = result["diagnostics"]
    repair = result["adaptive_reservation_audit"]
    sources = Counter(r["direction"] for r in movements)
    audit = result["independent_audit"]
    if len(complete) != diag["completed_flights"] or not audit["passed"]:
        raise ValueError("The calendar audit or completion count failed")
    data = dict(
        block_id=block, arm=arm, replicate=replicate, seed=result["config"]["seed"], horizon_h=72,
        movements=len(movements), inbound=sources["arrival"], outbound=sources["departure"],
        modeled_turns=len(turns), model_stands=result["config"]["n_stands"],
        used_stands=len({r["model_stand_id"] for r in turns}), gse=diag["fleet_size"], crews=diag["fleet_size"],
        completed=len(complete), incomplete_at_horizon=len(unfinished), completion_rate=len(complete) / len(turns),
        throughput_completions_per_h=len(complete) / 72,
        waiting_at_horizon=sum(r["final_status"] == "waiting" for r in turns),
        JH_min=(total_delay + total_censor) / len(turns),
        JH_completed_component_min=total_delay / len(turns), JH_censor_component_min=total_censor / len(turns),
        completed_mean_delay_min=total_delay / len(complete) if complete else None,
        mean_stand_wait_completed_min=statistics.fmean((r["on_block_s"] - r["work_release_s"]) / 60 for r in complete)
        if complete else None,
        completed_tasks=diag["completed_tasks"], total_tasks=len(result["tasks"]),
        events=diag["committed_events"], trips=diag["assignments"], peak_queue=diag["peak_queue_length"],
        peak_stand_waiting=diag["peak_stand_waiting"], interval_count=diag["accepted_resource_intervals"],
        repair_attempts=repair["attempts"], repairs_accepted=repair["accepted_repairs"],
        repair_fallbacks=repair["attempts"] - repair["accepted_repairs"], reclaimed_vehicle_s=repair["reclaimed_vehicle_seconds"],
        repair_rejections=repair["rejection_reasons"], all_calendar_checks_passed=audit["passed"],
        audit_counts=audit["checks"], simulation_s=result["runtime_seconds"],
        weather_slowed_turns=sum(r["speed_factor"] < 1 for r in turns),
        weather_unobserved_turns=sum(r["visibility_m"] is None for r in turns),
        realized_work_sha256=digest(sorted((t["id"], t["base_duration"], t["reservation_duration"]) for t in result["tasks"])),
        placement_sha256=digest(sorted((r["turn_id"], r["model_stand_id"], r["model_aircraft_type"]) for r in turns)),
    )
    days = []
    previous = 0
    for index in range(3):
        when = (date.fromisoformat(block) + timedelta(days=index)).isoformat()
        start, end = index * DAY, (index + 1) * DAY
        by_dir = Counter(r["direction"] for r in movements if r["date"] == when)
        completed_by_end = sum(ends_before(r["stand_service_exit_s"], end, index == 2) for r in turns)
        released_by_end = sum(r["work_release_s"] < end for r in turns)
        days.append(dict(block_id=block, date=when, arm=arm, replicate=replicate,
                         movements=sum(by_dir.values()), inbound=by_dir["arrival"], outbound=by_dir["departure"],
                         modeled_turns_released=sum(start <= r["work_release_s"] < end for r in turns),
                         completed=completed_by_end - previous, cumulative_completed=completed_by_end,
                         backlog_at_day_end=released_by_end - completed_by_end))
        previous = completed_by_end
    if sum(r["movements"] for r in days) != len(movements) or days[-1]["backlog_at_day_end"] != len(unfinished):
        raise ValueError("The daily release and completion accounting failed")
    return data, days, turns


def run_one(block, arm, replicate, out):
    suffix = "" if replicate == 0 else f"_R{replicate}"
    name = f"{block}_{arm}{suffix}"
    schedule, movements = load_block(block)
    weather = read_json(SOURCES / "weather_blocks.json")[block]
    config = dict(horizon_seconds=HORIZON, seed=BLOCKS[block] + 10 * replicate, lambda_bound=1.7,
                  stand_inventory=read_csv(DATA / "historical_stands.csv"), weather=weather)
    started = time.perf_counter()
    result = simulate(schedule, config, repair=arm == "REPAIR_FIFO")
    model_and_audit_s = time.perf_counter() - started
    archive = out / "raw" / (name + ".json.gz")
    write_raw(archive, result)
    write_json(out / "audit" / (name + ".json"), result["independent_audit"])
    data, days, turns = measure(result, schedule, movements, block, arm, replicate)
    data.update(input_sha256=digest({"schedule": schedule, "config": config}),
                raw_sha256=file_hash(archive), raw_bytes=archive.stat().st_size,
                model_and_audit_s=model_and_audit_s, python=platform.python_version())
    write_csv(out / "turns" / (name + ".csv"), turns)
    write_json(out / "rows" / (name + ".json"), {"summary": data, "days": days})
    return name, data["completed"], data["modeled_turns"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--replicates", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be at least one")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        tasks = [pool.submit(run_one, block, arm, rep, args.out.resolve())
                 for rep in REPLICATES[:args.replicates] for block in BLOCKS for arm in ARMS]
        for task in as_completed(tasks):
            name, completed, total = task.result()
            print(f"{name}: {completed}/{total} turns completed. Calendar audit passed.", flush=True)


if __name__ == "__main__":
    main()
