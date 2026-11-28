"""Audit the retained full raw export set without modifying it."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "runtime" / "vendor_py"))
sys.path.insert(0, str(ROOT.parent / "runtime"))
sys.path.insert(0, str(ROOT.parent / "runtime" / "model"))
sys.path.insert(0, str(ROOT))
from run_studies_m20 import certificate_audit, finite_audit, resource_audit, zone_audit

DEFAULT_RAW = ROOT.parent / "data" / "Raw_Exports_Full.zip"


def legacy_record_audit(result):
    issues = []
    records = result.get("adaptive_reservation_audit", {}).get("records", [])
    for record in records:
        if record["repaired_return"] > record["original_return"] + 1e-8:
            issues.append({"kind": "delayed_return", "assignment": record.get("assignment_id")})
        if abs((record["repaired_return"] - record["repaired_suffix_start"])
               - (record["original_return"] - record["original_suffix_start"])) > 1e-7:
            issues.append({"kind": "duration_changed", "assignment": record.get("assignment_id")})
    return {"passed": not issues, "issues": issues, "checked_records": len(records),
            "records_with_suffix_hash": sum(len(record.get("suffix_primitive_sha256", "")) == 64 for record in records)}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True, help="Path to Raw_Exports_Full.zip")
    parser.add_argument("--output", type=Path, default=ROOT / "full_raw_audit_M20.json")
    args = parser.parse_args()
    counts = Counter()
    issues = []
    per_file = []
    started = time.perf_counter()
    with ZipFile(args.raw) as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError("ZIP CRC failure: " + bad)
        for index, name in enumerate(archive.namelist(), 1):
            payload = archive.read(name)
            result = json.loads(gzip.decompress(payload).decode("utf8"))
            resource = resource_audit(result)
            zone = zone_audit(result)
            record = legacy_record_audit(result)
            finite = finite_audit(result)
            body_recorded = bool(result.get("physical_audit", {}).get("passed")
                                 or result.get("independent_audit", {}).get("passed"))
            counts["files"] += 1
            counts["body_recorded_pass"] += int(body_recorded)
            counts["resource_pass"] += int(resource["passed"])
            counts["zone_pass"] += int(zone["passed"])
            counts["record_pass"] += int(record["passed"])
            counts["finite_pass"] += int(not finite)
            counts["repair_records"] += record["checked_records"]
            counts["records_with_suffix_hash"] += record["records_with_suffix_hash"]
            counts["zone_intervals"] += zone["checked_intervals"]
            if not zone["passed"]:
                counts["zone_fail_files"] += 1
                issues.append({"file": name, "kind": "zone", "detail": zone["issues"][:5]})
            if not resource["passed"]:
                counts["resource_fail_files"] += 1
                issues.append({"file": name, "kind": "resource", "detail": resource["issues"][:5]})
            if not record["passed"]:
                counts["record_fail_files"] += 1
                issues.append({"file": name, "kind": "record", "detail": record["issues"][:5]})
            if finite:
                counts["finite_fail_files"] += 1
                issues.append({"file": name, "kind": "finite", "detail": finite[:5]})
            per_file.append({"file": name, "body_recorded_pass": body_recorded,
                             "resource_pass": resource["passed"], "zone_pass": zone["passed"],
                             "record_pass": record["passed"], "finite_pass": not finite,
                             "repair_records": record["checked_records"],
                             "records_with_suffix_hash": record["records_with_suffix_hash"],
                             "zone_intervals": zone["checked_intervals"]})
            if index % 200 == 0:
                print(json.dumps({"done": index, "elapsed": round(time.perf_counter() - started, 1)}), flush=True)
    report = dict(source=str(args.raw), source_sha256=sha256(args.raw),
                  counts=dict(counts), issues=issues, per_file=per_file,
                  scope="legacy retained/transfer/new raw audit; body pass is recorded, zone/resource/record/finite are recomputed",
                  note="Legacy M19 D/G files are retained as provenance and superseded by corrected M20 runs; failures are not silently omitted.")
    args.output.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({"counts": dict(counts), "issue_files": len(issues), "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
