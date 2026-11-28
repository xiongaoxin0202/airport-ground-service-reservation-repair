"""Portable M20 policy-bound, release-key, attribution and horizon studies.

All paths are relative to this file. The realized-work upper envelope from M19
is not used here. In the policy-bound studies the work cap and published bound
are both lambda*N, so every reservation is computable before realization.
"""
from __future__ import annotations

import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import os
import statistics
import sys
import tempfile
import time
import traceback
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import shapely

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
RUNTIME = WORK / "runtime"
OUT = ROOT / "results_M20"
HORIZONS = [3 * 3600, 4 * 3600, 6 * 3600, 8 * 3600]


def base_config(seed, fleet, condition, stands=4, window=None, schedule=3600,
                outage=0.08, level=1.7, variant="full", horizon=21600,
                outage_horizon=None):
    config = dict(
        seed=seed, layout="zbtj_geo", scale="S", n_flights=8, n_stands=stands,
        arrival_window_seconds=window if window is not None else (900 if condition == "nominal" else 450),
        horizon_seconds=horizon,
        visibility_speed_factor=1.0 if condition == "nominal" else 0.65,
        service_duration_scale=1.0, physical_fleet_per_category=fleet,
        body_clearance_m=0.75, candidate_vehicle_limit=2,
        aircraft_types=["A319", "A320", "A321", "E195"], operating_region="remote",
        policy_physical_forecast=False, policy_spatial_cell_m=20.0, hash_each_event=False,
        failure_rate=0.0, vehicle_outage_probability=outage,
        outage_duration_seconds=[600, 1800], service_log_sigma=0.20,
        flight_service_log_sigma=0.12, service_bound_multiplier=level,
        work_clip_multiplier=level, reservation_slack_multiplier=level,
        reservation_policy="nominal_bound", acceleration_mps2=0.65, braking_mps2=0.85,
        schedule_turnaround_seconds=schedule, boarding_passengers_per_minute=12.0,
        deboarding_passengers_per_minute=20.0, policy_evaluations=16,
        policy_beam_width=4, policy_max_ready_tasks=8, policy_flow_weight=0.10,
        repair_variant=variant,
    )
    if outage_horizon is not None:
        config["outage_window_horizon_seconds"] = outage_horizon
    return config


def jobs(study):
    result = []
    if study == "B":
        for level in (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.7):
            for seed in range(1750001, 1750021):
                for fleet in (1, 2):
                    for condition in ("nominal", "stress"):
                        for method in ("FIFO", "REPAIR_FIFO"):
                            result.append(dict(study=study, id=f"B_l{level:.1f}_{seed}_f{fleet}_{condition}_{method}",
                                               level=level, seed=seed, fleet=fleet, condition=condition, method=method,
                                               config=base_config(seed, fleet, condition, level=level)))
    elif study == "D":
        for seed in range(1750001, 1750021):
            for fleet in (1, 2):
                for condition in ("nominal", "stress"):
                    for method in ("FIFO", "REPAIR_FIFO"):
                        result.append(dict(study=study, id=f"D_{seed}_f{fleet}_{condition}_{method}",
                                           level=1.7, seed=seed, fleet=fleet, condition=condition, method=method,
                                           config=base_config(seed, fleet, condition, level=1.7)))
    elif study == "E":
        for level in (1.0, 1.2, 1.4, 1.7):
            for seed in range(1750001, 1750021):
                for method in ("FIFO", "REPAIR_FIFO"):
                    result.append(dict(study=study, id=f"E_l{level:.1f}_{seed}_{method}",
                                       level=level, seed=seed, fleet=4, condition="slack", method=method,
                                       config=base_config(seed, 4, "nominal", stands=8, window=1800,
                                                          schedule=14400, outage=0.0, level=level)))
    elif study == "G":
        for variant in ("crew_hold", "zone_hold"):
            for seed in range(1750001, 1750021):
                for fleet in (1, 2):
                    for condition in ("nominal", "stress"):
                        result.append(dict(study=study, id=f"G_{variant}_{seed}_f{fleet}_{condition}",
                                           level=1.7, seed=seed, fleet=fleet, condition=condition,
                                           method="REPAIR_" + variant.upper(), variant=variant,
                                           config=base_config(seed, fleet, condition, level=1.7, variant=variant)))
    elif study == "H":
        for seed in range(1750001, 1750021):
            for fleet in (1, 2):
                for condition in ("nominal", "stress"):
                    for method in ("FIFO", "REPAIR_FIFO"):
                        result.append(dict(study=study, id=f"H_{seed}_f{fleet}_{condition}_{method}",
                                           level=1.7, seed=seed, fleet=fleet, condition=condition, method=method,
                                           config=base_config(seed, fleet, condition, level=1.7,
                                                              horizon=28800, outage_horizon=21600)))
    else:
        raise ValueError(study)
    return result


def distance(result):
    total = 0.0
    horizon = result["config"]["horizon_seconds"]
    for record in result["physical_trajectories"]:
        if record["kind"] != "vehicle":
            continue
        for a, b in zip(record["keyframes"], record["keyframes"][1:]):
            if b["t"] <= a["t"] or a["t"] >= horizon:
                continue
            fraction = max(0.0, min(1.0, (horizon - a["t"]) / (b["t"] - a["t"])))
            total += math.hypot(b["x"] - a["x"], b["z"] - a["z"]) * fraction
    return total


def resource_audit(result):
    issues = []
    for field in ("vehicle_id", "crew_id"):
        owners = {a[field] for a in result["assignments"]}
        for owner in owners:
            trips = sorted((a for a in result["assignments"] if a[field] == owner), key=lambda a: a["dispatch_time"])
            for a, b in zip(trips, trips[1:]):
                if b["dispatch_time"] < a["completion_time"] - 1e-7:
                    issues.append(dict(kind=field, owner=owner, a=a["id"], b=b["id"]))
    for task in result["tasks"]:
        state = result["final_state"]["tasks"][task["id"]]
        if state["status"] not in ("assigned", "completed"):
            continue
        assignment = next(a for a in result["assignments"] if a["task_id"] == task["id"])
        for predecessor in task["predecessors"]:
            pred = result["final_state"]["tasks"][predecessor]
            if pred["status"] != "completed" or pred["completion"] > assignment["dispatch_time"] + 1e-7:
                issues.append(dict(kind="precedence", task=task["id"], predecessor=predecessor))
    return dict(passed=not issues, issues=issues)


def zone_audit(result):
    issues = []
    global_by_assignment = defaultdict(list)
    for resource in result.get("reservations", []):
        global_by_assignment[resource.get("assignment_id")].append(resource)
    checked = 0
    for assignment in result["assignments"]:
        local = assignment.get("reservations", [])
        global_view = global_by_assignment.get(assignment["id"], [])
        local_map = {(r.get("resource_id"), round(float(r["start"]), 6), round(float(r["end"]), 6)) for r in local}
        global_map = {(r.get("resource_id"), round(float(r["start"]), 6), round(float(r["end"]), 6)) for r in global_view}
        if local_map != global_map:
            issues.append(dict(kind="view_mismatch", assignment=assignment["id"],
                               local=sorted(local_map), global_view=sorted(global_map)))
        checked += len(local)
    by_zone = defaultdict(list)
    for assignment in result["assignments"]:
        for resource in assignment.get("reservations", []):
            by_zone[resource["resource_id"]].append((float(resource["start"]), float(resource["end"]), assignment["id"]))
    for zone, intervals in by_zone.items():
        intervals.sort()
        for a, b in zip(intervals, intervals[1:]):
            if b[0] < a[1] - 1e-7:
                issues.append(dict(kind="zone_overlap", zone=zone, a=a, b=b))
    return dict(passed=not issues, issues=issues, checked_intervals=checked)


def certificate_audit(result):
    issues = []
    records = result.get("adaptive_reservation_audit", {}).get("records", [])
    assignments = {a["id"]: a for a in result["assignments"]}
    for record in records:
        assignment = assignments.get(record.get("assignment_id"))
        if assignment is None:
            issues.append(dict(kind="missing_assignment", record=record.get("assignment_id")))
            continue
        if assignment.get("suffix_repair") != record:
            issues.append(dict(kind="record_mismatch", assignment=assignment["id"]))
        if len(record.get("suffix_primitive_sha256", "")) != 64:
            issues.append(dict(kind="missing_suffix_hash", assignment=assignment["id"]))
        if record["repaired_return"] > record["original_return"] + 1e-8:
            issues.append(dict(kind="delayed_return", assignment=assignment["id"]))
        if abs((record["repaired_return"] - record["repaired_suffix_start"])
               - (record["original_return"] - record["original_suffix_start"])) > 1e-7:
            issues.append(dict(kind="duration_changed", assignment=assignment["id"]))
    return dict(passed=not issues, issues=issues, checked_records=len(records))


def finite_audit(value, path="root"):
    issues = []
    if isinstance(value, float) and not math.isfinite(value):
        issues.append(path)
    elif isinstance(value, dict):
        for key, item in value.items():
            issues.extend(finite_audit(item, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            issues.extend(finite_audit(item, f"{path}[{index}]"))
    return issues


def geometry_audit(result):
    issues = []
    for obstacle in result.get("physical_obstacles", []):
        polygon = obstacle.get("polygon", [])
        if len(polygon) < 3:
            issues.append({"kind": "too_few_vertices", "id": obstacle.get("id")})
            continue
        try:
            shape = shapely.Polygon(polygon)
            if not shape.is_valid or shape.area <= 1e-12:
                issues.append({"kind": "invalid_or_empty", "id": obstacle.get("id")})
        except Exception as exc:
            issues.append({"kind": "geometry_error", "id": obstacle.get("id"), "error": repr(exc)})
    for node_id, node in result.get("network", {}).get("nodes", {}).items():
        second = node.get("z", node.get("y"))
        if second is None or not math.isfinite(float(node["x"])) or not math.isfinite(float(second)):
            issues.append({"kind": "nonfinite_node", "id": node_id})
    return dict(passed=not issues, issues=issues, obstacles=len(result.get("physical_obstacles", [])))


def reservation_audit(result):
    issues = []
    equal_to_realized = 0
    for task in result["tasks"]:
        nominal = float(task["predicted_duration"])
        level = float(result["config"]["reservation_slack_multiplier"])
        expected = math.ceil(nominal * level)
        actual = float(task["reservation_duration"])
        if abs(actual - expected) > 1e-7:
            issues.append(dict(task=task["id"], expected=expected, actual=actual))
        if float(task["duration"]) > expected + 1e-7:
            issues.append(dict(kind="overrun", task=task["id"]))
        if abs(actual - float(task["duration"])) <= 1e-7:
            equal_to_realized += 1
    return dict(passed=not issues, issues=issues, tasks=len(result["tasks"]),
                equal_to_realized=equal_to_realized)


def exogenous_key_audit(result):
    tasks = {t["id"]: t for t in result["tasks"]}
    flights = {f["id"]: f for f in result["flights"]}
    cache = {}
    visiting = set()

    def expected(tid):
        if tid in cache:
            return cache[tid]
        if tid in visiting:
            raise ValueError("cycle")
        visiting.add(tid)
        task = tasks[tid]
        flight = flights[task["flight_id"]]
        base = max(float(task["release"]), float(flight["arrival"]))
        value = max([expected(p) + float(tasks[p]["predicted_duration"])
                     for p in task["predecessors"]] or [base])
        visiting.remove(tid)
        cache[tid] = value
        return value

    issues = []
    for tid, task in tasks.items():
        if abs(float(task["exogenous_release_seconds"]) - expected(tid)) > 1e-7:
            issues.append(dict(task=tid, expected=expected(tid), actual=task["exogenous_release_seconds"]))
    return dict(passed=not issues, issues=issues, tasks=len(tasks))


class DualKeyFIFO:
    def __init__(self, mode="release"):
        self.mode = mode
        self.name = "FIFO_" + mode.upper()
        self.calls = 0
        self.disagreements = 0
        self.statistics = {}

    @staticmethod
    def _key(p, field):
        return (float(p[field]), float(p["service_start"]), float(p["deadline"]),
                (str(p["id"]), str(p["vehicle_id"])))

    def choose(self, candidates, context):
        ready = min(range(len(candidates)), key=lambda i: self._key(candidates[i], "ready_time"))
        release = min(range(len(candidates)), key=lambda i: self._key(candidates[i], "released_at"))
        self.calls += 1
        if ready != release:
            self.disagreements += 1
        return release if self.mode == "release" else ready


def outcomes(result, policy=None):
    flights = result["flights"]
    state = result["final_state"]["flights"]
    deps = [(f["id"], float(f["arrival"]), float(f["deadline"]), state[f["id"]].get("departure")) for f in flights]
    row = {}
    for horizon in HORIZONS:
        tag = f"h{int(horizon / 3600)}"
        completed, delays = 0, []
        for _, _, deadline, departure in deps:
            if departure is not None and departure <= horizon:
                completed += 1
                delays.append(max(0.0, departure - deadline) / 60.0)
        row[f"completed_{tag}"] = completed
        row[f"censored_{tag}"] = len(deps) - completed
        row[f"JH_{tag}"] = (sum(delays) + sum(max(0.0, horizon - deadline) / 60.0
                                               for _, _, deadline, departure in deps
                                               if departure is None or departure > horizon)) / len(deps)
        row[f"completed_mean_delay_{tag}"] = sum(delays) / len(delays) if delays else None
    horizon = 6 * 3600
    completed = [max(0.0, departure - deadline) / 60.0
                 for _, _, deadline, departure in deps if departure is not None and departure <= horizon]
    censored = [max(0.0, horizon - deadline) / 60.0
                for _, _, deadline, departure in deps if departure is None or departure > horizon]
    row["completed_mean_delay_h6"] = sum(completed) / len(completed) if completed else None
    row["censor_total_delay_h6"] = sum(censored)
    row["total_delay_h6"] = sum(completed) + sum(censored)
    row["censor_share_h6"] = sum(censored) / row["total_delay_h6"] if row["total_delay_h6"] else None
    row["completed"] = result["diagnostics"]["completed_flights"]
    row["censored"] = result["diagnostics"]["censored_flights"]
    row["tasks"] = result["diagnostics"]["completed_tasks"]
    row["events"] = len(result["events"])
    row["dist_m"] = distance(result)
    row["dist_per_completed_km"] = row["dist_m"] / 1000.0 / row["completed"] if row["completed"] else None
    audit = result.get("adaptive_reservation_audit", {})
    row["repair_attempts"] = audit.get("attempts", 0)
    row["repair_accepted"] = audit.get("accepted_repairs", 0)
    row["reclaimed_s"] = audit.get("reclaimed_vehicle_seconds", 0)
    row["repair_ceil_jumps"] = audit.get("ceil_jumps", 0)
    row["reject_no_hold"] = audit.get("rejection_reasons", {}).get("no_unused_hold", 0)
    row["reject_no_suffix"] = audit.get("rejection_reasons", {}).get("no_suffix", 0)
    row["reject_no_earlier"] = audit.get("rejection_reasons", {}).get("no_earlier_start", 0)
    row["runtime_s"] = result["runtime_seconds"]
    row["decision_count"] = result["diagnostics"]["decision_count"]
    if policy is not None:
        row["dual_key_calls"] = policy.calls
        row["dual_key_disagreements"] = policy.disagreements
    return row


def worker_init():
    cache = Path(tempfile.gettempdir()) / "m20_private" / str(os.getpid())
    cache.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(cache)
    sys.dont_write_bytecode = True


def run_job(job):
    worker_init()
    sys.path.insert(0, str(RUNTIME / "vendor_py"))
    sys.path.insert(0, str(RUNTIME))
    sys.path.insert(0, str(RUNTIME / "model"))
    from adaptive_engine import CompletionRepairSimulator
    from safe_apron.engine import Simulator
    from body_audit import validate_result

    raw_path = OUT / "raw" / job["study"] / (job["id"] + ".json.gz")
    row_path = OUT / "rows" / (job["id"] + ".json")
    if row_path.exists() and raw_path.exists():
        return json.loads(row_path.read_text(encoding="utf8"))
    started = time.perf_counter()
    policy = None
    if job["study"] == "D":
        policy = DualKeyFIFO("release")
        cls = CompletionRepairSimulator if job["method"] == "REPAIR_FIFO" else Simulator
        simulator = cls(copy.deepcopy(job["config"]), policy, 1)
    else:
        cls = CompletionRepairSimulator if job["method"].startswith("REPAIR") else Simulator
        simulator = cls(copy.deepcopy(job["config"]), "FIFO", 1)
    build_seconds = time.perf_counter() - started
    result = simulator.run()
    loop_seconds = result["runtime_seconds"]
    body = validate_result(result)
    resource = resource_audit(result)
    zone = zone_audit(result)
    certificate = certificate_audit(result)
    reservation = reservation_audit(result)
    finite = finite_audit(result)
    geometry = geometry_audit(result)
    exogenous = exogenous_key_audit(result) if job["study"] == "D" else dict(passed=True, issues=[], tasks=0)
    result["physical_audit"] = body
    result["resource_reconstruction"] = resource
    result["zone_reconstruction"] = zone
    result["repair_record_audit"] = certificate
    result["reservation_information_audit"] = reservation
    result["finite_value_audit"] = dict(passed=not finite, issues=finite)
    result["geometry_schema_audit"] = geometry
    result["exogenous_key_audit"] = exogenous
    audit_seconds = time.perf_counter() - started - build_seconds - loop_seconds
    audits = [body, resource, zone, certificate, reservation, geometry, exogenous]
    if not all(item["passed"] for item in audits) or finite:
        raise RuntimeError("Audit failed for " + job["id"] + ": " + json.dumps(
            {"body": body, "resource": resource, "zone": zone, "certificate": certificate,
             "reservation": reservation, "geometry": geometry, "exogenous": exogenous, "finite": finite}, ensure_ascii=False)[:2000])
    row = dict(id=job["id"], study=job["study"], method=job["method"], level=job["level"],
               seed=job["seed"], fleet=job["fleet"], condition=job["condition"],
               variant=job.get("variant", "full"), build_s=build_seconds, audit_s=audit_seconds,
               total_s=time.perf_counter() - started, body_audit=True, resource_audit=True,
               zone_audit=True, certificate_audit=True, reservation_audit=True, geometry_audit=True,
               zone_intervals=zone["checked_intervals"], repair_records=certificate["checked_records"],
               reservation_equals_realized=reservation["equal_to_realized"])
    row.update(outcomes(result, policy))
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    row_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw_path, "wt", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
    row_path.write_text(json.dumps(row, indent=2), encoding="utf8")
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--study", choices=["B", "D", "E", "G", "H"], required=True)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--clean", action="store_true")
    args = parser.parse_args()
    if args.clean and OUT.exists():
        import shutil
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    selected = jobs(args.study)
    print(json.dumps({"study": args.study, "jobs": len(selected), "workers": args.workers}), flush=True)
    rows, failures = [], []
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers, initializer=worker_init) as pool:
        futures = {pool.submit(run_job, job): job for job in selected}
        for future in as_completed(futures):
            job = futures[future]
            try:
                rows.append(future.result())
            except Exception as exc:
                failures.append(dict(job=job["id"], error=str(exc), traceback=traceback.format_exc()))
                print("FAIL", job["id"], exc, flush=True)
            if (len(rows) + len(failures)) % 20 == 0:
                print(json.dumps({"done": len(rows), "failed": len(failures),
                                  "elapsed": round(time.perf_counter() - started, 1)}), flush=True)
    rows.sort(key=lambda row: row["id"])
    csv_path = OUT / f"rows_{args.study}.csv"
    fields = sorted({key for row in rows for key in row})
    with csv_path.open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(study=args.study, jobs=len(selected), completed=len(rows), failures=failures,
                    elapsed_seconds=time.perf_counter() - started, csv=str(csv_path.relative_to(ROOT)),
                    all_audits_pass=all(row["body_audit"] and row["resource_audit"] and row["zone_audit"]
                                        and row["certificate_audit"] and row["reservation_audit"]
                                        and row.get("geometry_audit", True) for row in rows),
                    reservation_policy="nominal_bound", work_cap_equals_bound=True)
    (OUT / f"manifest_{args.study}.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(json.dumps(manifest, indent=2), flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
