"""Targeted M20 export fault challenges, including malformed and cross-view cases."""
from __future__ import annotations

import copy
import gzip
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "runtime" / "vendor_py"))
sys.path.insert(0, str(ROOT.parent / "runtime"))
sys.path.insert(0, str(ROOT.parent / "runtime" / "model"))
from body_audit import validate_result
from run_studies_m20 import certificate_audit, finite_audit, geometry_audit, reservation_audit, resource_audit, zone_audit

RAW = ROOT / "results_M20" / "raw" / "B" / "B_l1.7_1750001_f1_nominal_REPAIR_FIFO.json.gz"
ALT = ROOT / "results_M20" / "raw" / "B" / "B_l1.7_1750002_f1_nominal_REPAIR_FIFO.json.gz"
OUT = ROOT / "fault_injection_M20.json"
TIME_KEYS = {
    "time", "t", "start", "end", "arrival", "planned_arrival", "deadline", "release",
    "dispatch_time", "departure_time", "service_start", "service_end", "planned_service_end",
    "completion_time", "initial_completion_time", "observed_at", "original_suffix_start",
    "repaired_suffix_start", "original_return", "repaired_return", "requested_start",
    "guarded_start", "on_block", "departure", "completion", "available_at", "horizon_seconds",
}


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()).decode("utf8"))


def metadata_audit(result):
    issues = []
    geometry_hash = str(result.get("diagnostics", {}).get("geometry_sha256", ""))
    if not re.fullmatch(r"[0-9a-f]{64}", geometry_hash) or set(geometry_hash) == {"0"}:
        issues.append("geometry_sha256")
    if not result.get("system", {}).get("source_scene"):
        issues.append("source_scene")
    if result.get("config", {}).get("reservation_policy") != "nominal_bound":
        issues.append("reservation_policy")
    return {"passed": not issues, "issues": issues}


def audits(result):
    body = validate_result(result)
    resource = resource_audit(result)
    zone = zone_audit(result)
    certificate = certificate_audit(result)
    reservation = reservation_audit(result)
    finite = finite_audit(result)
    geometry = geometry_audit(result)
    metadata = metadata_audit(result)
    return {"body": body, "resource": resource, "zone": zone, "certificate": certificate,
            "reservation": reservation, "finite": {"passed": not finite, "issues": finite},
            "geometry": geometry, "metadata": metadata}


def translate(value, offset):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in TIME_KEYS and isinstance(item, (int, float)) and not isinstance(item, bool):
                out[key] = item + offset
            else:
                out[key] = translate(item, offset)
        return out
    if isinstance(value, list):
        return [translate(item, offset) for item in value]
    return value


def same_resource_assignments(result, field):
    groups = {}
    for assignment in result["assignments"]:
        groups.setdefault(assignment[field], []).append(assignment)
    return next(group for group in groups.values() if len(group) >= 2)


def mutation_cases(base):
    cases = []
    for index in range(8):
        item = copy.deepcopy(base)
        a, b = same_resource_assignments(item, "vehicle_id")[:2]
        b["dispatch_time"] = a["completion_time"] - 1.0
        cases.append((f"vehicle_overlap_{index}", item))
    for index in range(8):
        item = copy.deepcopy(base)
        a, b = same_resource_assignments(item, "crew_id")[:2]
        b["dispatch_time"] = a["completion_time"] - 1.0
        cases.append((f"crew_overlap_{index}", item))
    for index in range(8):
        item = copy.deepcopy(base)
        resource = item["reservations"][0]
        other = next(r for r in item["reservations"][1:] if r["resource_id"] == resource["resource_id"])
        other["start"] = resource["start"]
        other["end"] = resource["end"] + 1.0
        cases.append((f"zone_overlap_{index}", item))
    for index in range(8):
        item = copy.deepcopy(base)
        task = next(t for t in item["tasks"] if t["predecessors"])
        predecessor = task["predecessors"][0]
        assignment = next(a for a in item["assignments"] if a["task_id"] == task["id"])
        item["final_state"]["tasks"][predecessor]["completion"] = assignment["dispatch_time"] + 1.0
        cases.append((f"precedence_{index}", item))
    for index, value in enumerate((float("nan"), float("inf"), float("-inf"))):
        item = copy.deepcopy(base)
        item["assignments"][index]["service_start"] = value
        cases.append((f"nonfinite_{index}", item))
    for index in range(3):
        item = copy.deepcopy(base)
        polygon = item["physical_obstacles"][index]["polygon"]
        if index == 0:
            item["physical_obstacles"][index]["polygon"] = []
        elif index == 1:
            item["physical_obstacles"][index]["polygon"] = [polygon[0], polygon[0], polygon[0]]
        else:
            item["physical_obstacles"][index]["polygon"] = [polygon[0], polygon[1], polygon[0], polygon[2]]
        cases.append((f"degenerate_geometry_{index}", item))
    for index in range(3):
        item = copy.deepcopy(base)
        item["assignments"][index]["reservations"][0]["end"] += 5.0
        cases.append((f"cross_view_{index}", item))
    for index in range(3):
        item = copy.deepcopy(base)
        item["diagnostics"]["geometry_sha256"] = "0" * 64
        cases.append((f"metadata_hash_{index}", item))
    return cases


def main():
    base, alternate = load(RAW), load(ALT)
    records = []
    for name, item in mutation_cases(base):
        try:
            result = audits(item)
            passed = all(value["passed"] for value in result.values())
            error = None
        except Exception as exc:
            passed = False
            result = {}
            error = repr(exc)
        records.append({"case": name, "kind": "fault", "detected": not passed, "error": error,
                        "failed_checks": [key for key, value in result.items() if not value["passed"]]})
    controls = [("unchanged", base), ("independent_valid_export", alternate),
                ("complete_time_translation", translate(base, 1234.0))]
    for name, item in controls:
        result = audits(item)
        passed = all(value["passed"] for value in result.values())
        records.append({"case": name, "kind": "control", "accepted": passed,
                        "failed_checks": [key for key, value in result.items() if not value["passed"]]})
    faults = [record for record in records if record["kind"] == "fault"]
    control_records = [record for record in records if record["kind"] == "control"]
    report = {"fault_cases": len(faults), "detected": sum(record["detected"] for record in faults),
              "controls": len(control_records), "accepted": sum(record["accepted"] for record in control_records),
              "records": records,
              "scope": "targeted mutations and three controls; not incident prevalence or population diagnostic sensitivity"}
    OUT.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({key: value for key, value in report.items() if key != "records"}, indent=2))
    if report["detected"] != report["fault_cases"] or report["accepted"] != report["controls"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
