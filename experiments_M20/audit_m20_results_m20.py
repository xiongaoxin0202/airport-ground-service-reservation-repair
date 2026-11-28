"""Recompute schema, resource, zone, record and information audits for all M20 raw exports."""
from __future__ import annotations

import gzip
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "runtime" / "vendor_py"))
sys.path.insert(0, str(ROOT.parent / "runtime"))
sys.path.insert(0, str(ROOT.parent / "runtime" / "model"))
sys.path.insert(0, str(ROOT))
from run_studies_m20 import (certificate_audit, exogenous_key_audit, finite_audit,
                             geometry_audit, reservation_audit, resource_audit, zone_audit)


def main():
    counts = Counter()
    issues = []
    per_file = []
    started = time.perf_counter()
    for path in sorted((ROOT / "results_M20" / "raw").rglob("*.json.gz")):
        result = json.loads(gzip.decompress(path.read_bytes()).decode("utf8"))
        checks = {
            "resource": resource_audit(result),
            "zone": zone_audit(result),
            "record": certificate_audit(result),
            "reservation": reservation_audit(result),
            "geometry": geometry_audit(result),
            "finite": {"passed": not finite_audit(result), "issues": finite_audit(result)},
        }
        if path.parent.name == "D":
            checks["exogenous"] = exogenous_key_audit(result)
        body_recorded = bool(result.get("physical_audit", {}).get("passed"))
        counts["files"] += 1
        counts["body_recorded_pass"] += int(body_recorded)
        for name, check in checks.items():
            counts[name + "_pass"] += int(check["passed"])
            if not check["passed"]:
                issues.append({"file": str(path.relative_to(ROOT)), "check": name, "detail": check["issues"][:5]})
        per_file.append({"file": str(path.relative_to(ROOT)), "body_recorded_pass": body_recorded,
                         **{name: check["passed"] for name, check in checks.items()}})
        if counts["files"] % 200 == 0:
            print(json.dumps({"done": counts["files"], "elapsed": round(time.perf_counter() - started, 1)}), flush=True)
    report = {"counts": dict(counts), "issues": issues, "per_file": per_file,
              "scope": "all corrected M20 quality raw exports; body pass recorded, other checks recomputed"}
    (ROOT / "m20_results_audit_M20.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({"counts": dict(counts), "issue_count": len(issues)}, indent=2))
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
