"""Single-process, warmed, alternating-order repair cost measurement for M20."""
from __future__ import annotations

import argparse
import copy
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
RUNTIME = WORK / "runtime"
OUT = ROOT / "results_M20" / "rows_F_M20.csv"
sys.path.insert(0, str(RUNTIME / "vendor_py"))
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "model"))

from adaptive_engine import CompletionRepairSimulator
from safe_apron.engine import Simulator
from body_audit import validate_result
from run_studies_m20 import base_config, certificate_audit, reservation_audit, resource_audit, zone_audit


def execute(config, method):
    started = time.perf_counter()
    cls = CompletionRepairSimulator if method == "REPAIR_FIFO" else Simulator
    simulator = cls(copy.deepcopy(config), "FIFO", 1)
    build = time.perf_counter() - started
    result = simulator.run()
    loop = result["runtime_seconds"]
    audit_started = time.perf_counter()
    body = validate_result(result)
    resource = resource_audit(result)
    zone = zone_audit(result)
    certificate = certificate_audit(result)
    reservation = reservation_audit(result)
    if not all(item["passed"] for item in (body, resource, zone, certificate, reservation)):
        raise RuntimeError("Cost-run audit failed")
    audit = time.perf_counter() - audit_started
    return dict(build_s=build, loop_s=loop, audit_s=audit, total_s=time.perf_counter() - started,
                completed=result["diagnostics"]["completed_flights"],
                repair_attempts=result.get("adaptive_reservation_audit", {}).get("attempts", 0),
                repair_accepted=result.get("adaptive_reservation_audit", {}).get("accepted_repairs", 0))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    pairs = [(seed, fleet, condition)
             for seed in range(1810001, 1810011)
             for fleet in (1, 2)
             for condition in ("nominal", "stress")]
    warm_config = base_config(pairs[0][0], pairs[0][1], pairs[0][2], level=1.7)
    execute(warm_config, "FIFO")
    execute(warm_config, "REPAIR_FIFO")
    rows = []
    for pair_index, (seed, fleet, condition) in enumerate(pairs):
        config = base_config(seed, fleet, condition, level=1.7)
        order = ("FIFO", "REPAIR_FIFO") if pair_index % 2 == 0 else ("REPAIR_FIFO", "FIFO")
        for repeat in range(args.repeat):
            order = ("FIFO", "REPAIR_FIFO") if (pair_index + repeat) % 2 == 0 else ("REPAIR_FIFO", "FIFO")
            for position, method in enumerate(order):
                measured = execute(config, method)
                rows.append(dict(seed=seed, fleet=fleet, condition=condition, method=method,
                                 repeat=repeat, pair_index=pair_index, order_position=position, **measured))
                print(json.dumps({"done": len(rows), "pairs": len(pairs), "seed": seed,
                                  "fleet": fleet, "condition": condition, "method": method}), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(rows=len(rows), pairs=len(pairs), repeats=args.repeat,
                    workers=1, warmup="one untimed execution per method before timed pairs",
                    ordering="alternating FIFO/repair order by pair index",
                    host="single local process; no concurrent M20 simulation campaign")
    (OUT.parent / "manifest_F_M20.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
