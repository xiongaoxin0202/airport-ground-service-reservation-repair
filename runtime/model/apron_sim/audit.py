"""Independent checks on exported execution records.

The auditor does not call the dispatch, routing or reservation implementation.
Intervals are interpreted as half-open [start, end). Geometry uses continuous
linear motion over each recorded segment, so a crossing between endpoints is
not hidden by a coarse sampling interval. These checks verify software/model
consistency on synthetic inputs; they do not establish airport validity.
"""
from __future__ import annotations

from collections import defaultdict
import math
from typing import Any


TOL = 1e-7


def _overlap(a, b):
    return max(a["start"], b["start"]) < min(a["end"], b["end"]) - TOL


def closest_approach(a: dict, b: dict):
    """Return (distance metres, time seconds) for two overlapping segments."""
    lo, hi = max(a["start"], b["start"]), min(a["end"], b["end"])
    if hi <= lo + TOL:
        return None

    def motion(segment):
        dt = segment["end"] - segment["start"]
        vx = (segment["x1"] - segment["x0"]) / dt
        vy = (segment["y1"] - segment["y0"]) / dt
        return (segment["x0"] + vx * (lo - segment["start"]),
                segment["y0"] + vy * (lo - segment["start"]), vx, vy)

    ax, ay, avx, avy = motion(a)
    bx, by, bvx, bvy = motion(b)
    rx, ry, vx, vy = ax - bx, ay - by, avx - bvx, avy - bvy
    vv = vx * vx + vy * vy
    delta = max(0.0, min(hi - lo, -(rx * vx + ry * vy) / vv)) if vv else 0.0
    return math.hypot(rx + vx * delta, ry + vy * delta), lo + delta


def _calendar_conflicts(intervals):
    groups = defaultdict(list)
    for interval in intervals:
        groups[str(interval["resource_id"])].append(interval)
    for resource, items in groups.items():
        items.sort(key=lambda x: (x["start"], x["end"], str(x.get("assignment_id", ""))))
        active = []
        for item in items:
            active = [other for other in active if other["end"] > item["start"] + TOL]
            for other in active:
                if item.get("assignment_id") == other.get("assignment_id"):
                    continue
                if _overlap(item, other):
                    yield resource, other, item
            active.append(item)


def replay_run(result: dict) -> dict:
    """Reconstruct committed task/assignment status from events, independently.

    No engine state transition functions or stored state hashes are used. The
    replay intentionally compares semantic fields rather than merely trusting
    the final event's supplied hash. Export details are described in the report.
    """
    tasks = {str(task["id"]): {"status": "pending"} for task in result.get("tasks", [])}
    assignments = {}
    issues = []
    seen_events = set()
    last_time = -math.inf
    for event in result.get("events", []):
        event_id = event.get("event_id")
        if event_id in seen_events:
            issues.append({"code": "replay_duplicate_event", "event_id": event_id})
        seen_events.add(event_id)
        now = event.get("time", event.get("time_tick", 0))
        if now < last_time - TOL:
            issues.append({"code": "replay_time_reversal", "event_id": event_id})
        last_time = now
        payload = event.get("payload", {})
        kind = event.get("type", "")
        assignment = payload.get("assignment")
        if assignment is not None:
            aid = str(assignment["id"])
            if aid in assignments:
                issues.append({"code": "replay_duplicate_assignment", "assignment_id": aid})
            assignments[aid] = assignment
            task_id = str(assignment["task_id"])
            if task_id not in tasks:
                issues.append({"code": "replay_unknown_task", "task_id": task_id})
            else:
                tasks[task_id] = {"status": "assigned", "assignment_id": aid}
        task_id = payload.get("task_id")
        if task_id is not None:
            task_id = str(task_id)
            if task_id not in tasks:
                issues.append({"code": "replay_unknown_task", "task_id": task_id})
                continue
            if kind in {"service_start", "task_start"}:
                tasks[task_id]["status"] = "running"
                tasks[task_id]["service_start"] = now
            elif kind in {"service_end", "task_complete", "task_completed", "complete"}:
                tasks[task_id]["status"] = "completed"
                tasks[task_id]["service_end"] = now

    final = result.get("final_state", {})
    final_tasks = final.get("tasks", {})
    if isinstance(final_tasks, list):
        final_tasks = {str(task["id"]): task for task in final_tasks}
    matched = 0
    for task_id, task in tasks.items():
        if task_id not in final_tasks:
            issues.append({"code": "replay_task_missing_final", "task_id": task_id})
            continue
        actual = final_tasks[task_id]
        actual_status = actual if isinstance(actual, str) else actual.get("status")
        if task["status"] != actual_status:
            issues.append({"code": "replay_task_status", "task_id": task_id,
                           "replayed": task["status"], "final": actual_status})
        else:
            matched += 1
    if set(final_tasks) != set(tasks):
        issues.append({"code": "replay_task_inventory"})
    exported = {str(a["id"]): a for a in result.get("assignments", [])}
    if assignments != exported:
        issues.append({"code": "replay_assignment_inventory",
                       "replayed_count": len(assignments), "exported_count": len(exported)})
    if not result.get("events"):
        issues.append({"code": "replay_missing_trace"})
    return {"passed": not issues, "issues": issues, "tasks_compared": len(tasks),
            "task_status_matches": matched, "assignments_reconstructed": len(assignments),
            "scope": "task status and complete committed assignment records",
            "tasks": tasks}


def audit_run(result: dict, *, expect_safe: bool = True) -> dict:
    """Check identity, precedence, conservation, capacities and swept geometry."""
    issues: list[dict[str, Any]] = []

    def issue(code, category="integrity", **context):
        issues.append({"code": code, "category": category, **context})

    tasks = {str(task["id"]): task for task in result.get("tasks", [])}
    if len(tasks) != len(result.get("tasks", [])):
        issue("duplicate_task_id")
    assignments = result.get("assignments", [])
    assigned = {}
    vehicle_intervals, crew_intervals, stand_intervals, segments = [], [], [], []
    for assignment in assignments:
        aid, tid = str(assignment["id"]), str(assignment["task_id"])
        if tid not in tasks:
            issue("unknown_assignment_task", task_id=tid)
            continue
        if tid in assigned:
            issue("duplicate_task_assignment", task_id=tid)
        assigned[tid] = assignment
        task = tasks[tid]
        dispatch, start, end, complete = (assignment[key] for key in
                                         ("dispatch_time", "service_start", "service_end", "completion_time"))
        if not all(math.isfinite(t) for t in (dispatch, start, end, complete)):
            issue("nonfinite_time", assignment_id=aid)
            continue
        if not dispatch <= start + TOL or not start < end or not end <= complete + TOL:
            issue("assignment_time_order", assignment_id=aid)
        if start < task["release"] - TOL:
            issue("release_violation", "safety", task_id=tid)
        if abs(end - start - task["duration"]) > TOL:
            issue("service_duration", assignment_id=aid, actual=end - start, required=task["duration"])
        if assignment["vehicle_type"] != task["vehicle_type"]:
            issue("vehicle_type", "safety", assignment_id=aid)
        base = {"start": dispatch, "end": complete, "assignment_id": aid}
        vehicle_intervals.append({**base, "resource_id": assignment["vehicle_id"]})
        crew_intervals.append({**base, "resource_id": assignment["crew_id"]})
        for interval in assignment.get("stand_reservations", []):
            stand_intervals.append({**interval, "assignment_id": aid})
        previous = None
        for index, segment in enumerate(assignment.get("route_segments", [])):
            segment = {**segment, "assignment_id": aid, "vehicle_id": assignment["vehicle_id"]}
            if segment["end"] <= segment["start"]:
                issue("nonpositive_motion_interval", assignment_id=aid, segment=index)
                continue
            if segment["start"] < dispatch - TOL or segment["end"] > start + TOL:
                issue("motion_outside_dispatch_window", assignment_id=aid, segment=index)
            euclidean = math.hypot(segment["x1"] - segment["x0"], segment["y1"] - segment["y0"])
            if abs(euclidean - segment["distance_m"]) > TOL:
                issue("motion_distance", assignment_id=aid, segment=index)
            if previous is not None:
                if segment["start"] < previous["end"] - TOL:
                    issue("vehicle_motion_overlap", "safety", assignment_id=aid, segment=index)
                if abs(segment["x0"] - previous["x1"]) > TOL or abs(segment["y0"] - previous["y1"]) > TOL:
                    issue("motion_teleport", assignment_id=aid, segment=index)
            previous = segment
            segments.append(segment)
    for tid, assignment in assigned.items():
        for parent in tasks[tid].get("predecessors", []):
            parent = str(parent)
            if parent not in assigned:
                issue("unassigned_predecessor", "safety", task_id=tid, predecessor=parent)
            elif assignment["service_start"] < assigned[parent]["service_end"] - TOL:
                issue("precedence_violation", "safety", task_id=tid, predecessor=parent)

    conflict_counts = {}
    for kind, intervals in (("vehicle", vehicle_intervals), ("crew", crew_intervals),
                            ("stand", stand_intervals), ("reservation", result.get("reservations", []))):
        count = 0
        for resource, a, b in _calendar_conflicts(intervals):
            count += 1
            if count <= 100:
                issue(f"{kind}_overlap", "safety", resource_id=resource,
                      assignments=[a.get("assignment_id"), b.get("assignment_id")],
                      overlap=[max(a["start"], b["start"]), min(a["end"], b["end"])])
        conflict_counts[kind] = count

    # An O(m^2) independent geometric oracle for verification-sized traces.
    # The production router is deliberately not reused here.
    clearance = result.get("model", {}).get("minimum_separation_m", 0.0)
    geometric_conflicts = 0
    minimum_separation = math.inf
    for i, a in enumerate(segments):
        for b in segments[i + 1:]:
            if a["vehicle_id"] == b["vehicle_id"]:
                continue
            closest = closest_approach(a, b)
            if closest is None:
                continue
            distance, when = closest
            minimum_separation = min(minimum_separation, distance)
            if distance < max(clearance - TOL, TOL):
                geometric_conflicts += 1
                if geometric_conflicts <= 100:
                    issue("swept_motion_conflict", "safety", time=when, distance_m=distance,
                          required_separation_m=clearance,
                          assignments=[a["assignment_id"], b["assignment_id"]])
    conflict_counts["geometry"] = geometric_conflicts

    replay = replay_run(result)
    for replay_issue in replay["issues"]:
        issue(replay_issue["code"], **{k: v for k, v in replay_issue.items() if k != "code"})
    integrity_passed = not any(item["category"] == "integrity" for item in issues)
    safety_passed = not any(item["category"] == "safety" for item in issues)
    return {
        "passed": integrity_passed and (safety_passed or not expect_safe),
        "integrity_passed": integrity_passed, "safety_passed": safety_passed,
        "expect_safe": expect_safe, "issues": issues, "conflict_counts": conflict_counts,
        "minimum_swept_separation_m": None if math.isinf(minimum_separation) else minimum_separation,
        "replay": replay,
        "checks": {"tasks": len(tasks), "assignments": len(assignments),
                   "motion_segments": len(segments), "events": len(result.get("events", []))},
        "scope": "synthetic-model software verification; no empirical airport validation",
    }
