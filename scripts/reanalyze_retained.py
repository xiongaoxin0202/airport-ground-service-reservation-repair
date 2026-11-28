"""Recompute resource-hold arm means and matched scaling summaries.

Accepts either a repository root or Reproducibility_Archive_M21.zip.
"""
import argparse
import csv
import io
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, quantiles
from zipfile import ZipFile


def _read_inputs(source):
    source = Path(source)
    if source.is_dir():
        analysis = json.loads((source / "experiments_M20" / "analysis_M20.json").read_text(encoding="utf8"))
        holds = {}
        for arm in ("crew_hold", "zone_hold"):
            rows = [
                json.loads(path.read_text(encoding="utf8"))
                for path in sorted((source / "experiments_M20" / "results_M20" / "rows").glob(f"G_{arm}_*.json"))
            ]
            holds[arm] = rows
        scale_file = source / "experiments_M21" / "results_M21" / "rows_M21.csv"
        scale_rows = list(csv.DictReader(io.StringIO(scale_file.read_text(encoding="utf-8-sig"))))
        return analysis, holds, scale_rows

    with ZipFile(source) as archive:
        names = archive.namelist()
        analysis_name = next(name for name in names if name.endswith("/analysis_M20.json"))
        analysis = json.loads(archive.read(analysis_name))
        holds = {}
        for arm in ("crew_hold", "zone_hold"):
            holds[arm] = [
                json.loads(archive.read(name))
                for name in names
                if f"/rows/G_{arm}_" in name and name.endswith(".json")
            ]
        scale_name = next(name for name in names if name.endswith("/rows_M21.csv"))
        scale_rows = list(csv.DictReader(io.StringIO(archive.read(scale_name).decode("utf-8-sig"))))
        return analysis, holds, scale_rows


def reanalyze(source):
    analysis, hold_rows, scale_rows = _read_inputs(source)
    summaries = analysis["old"]["summaries"]
    static = summaries["FIFO"]["JH_h6"]["mean"]
    full = summaries["REPAIR_FIFO"]["JH_h6"]["mean"]
    holds = {}
    for arm in ("crew_hold", "zone_hold"):
        rows = hold_rows[arm]
        assert len(rows) == 80
        assert len({(x["seed"], x["fleet"], x["condition"]) for x in rows}) == 80
        arm_mean = mean(x["JH_h6"] for x in rows)
        attribution = analysis["attribution"][arm]
        versus_static = attribution["versus_static_JH"]
        versus_hold = attribution["versus_full_JH"]
        assert math.isclose(arm_mean - static, versus_static["mean"], abs_tol=1e-10)
        assert math.isclose(full - arm_mean, versus_hold["mean"], abs_tol=1e-10)
        stats = ("mean", "lo", "hi", "n")
        holds[arm] = {
            "hold_mean": arm_mean,
            "static_mean": static,
            "full_mean": full,
            "full_minus_hold_JH": {k: versus_hold[k] for k in stats},
            "full_minus_hold_completed": {k: attribution["versus_full_completed"][k] for k in stats},
        }

    assert len(scale_rows) == 320
    groups = defaultdict(dict)
    for row in scale_rows:
        assert row["status"] == "success" and row["n_stands"] == "4"
        for name in ("body", "resource", "zone", "record", "reservation", "geometry", "finite"):
            assert row[f"{name}_audit"] == "True"
        key = tuple(row[k] for k in ("n_flights", "seed", "fleet", "condition"))
        assert row["method"] not in groups[key]
        groups[key][row["method"]] = row

    scale = {}
    for n in (8, 16, 32, 64):
        pairs = [(pair["FIFO"], pair["REPAIR_FIFO"]) for key, pair in groups.items() if int(key[0]) == n]
        assert len(pairs) == 40
        ratios = [float(b["runtime_s"]) / float(a["runtime_s"]) for a, b in pairs]
        q1, _, q3 = quantiles(ratios, n=4, method="inclusive")
        all_rows = [row for pair in pairs for row in pair]
        scale[n] = {
            "pairs": len(pairs),
            "time_ratio_median": median(ratios),
            "time_ratio_IQR": [q1, q3],
            "events_mean_static": mean(int(a["events"]) for a, _ in pairs),
            "events_mean_repair": mean(int(b["events"]) for _, b in pairs),
            "completed_mean_pooled": mean(int(r["completed_h6"]) for r in all_rows),
            "censored_mean_pooled": mean(int(r["censored_h6"]) for r in all_rows),
        }
    return {
        "resource_holds": holds,
        "scaling": scale,
        "scaling_audited_runs": len(scale_rows),
        "scaling_attempts": sum(int(r["repair_attempts"]) for r in scale_rows),
        "scaling_accepted": sum(int(r["repair_accepted"]) for r in scale_rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Repository root or Reproducibility_Archive_M21.zip")
    args = parser.parse_args()
    print(json.dumps(reanalyze(args.source), indent=2))
