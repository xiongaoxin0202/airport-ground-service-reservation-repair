"""Generate the condensed M21 main and appendix tables."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
M20_MAIN = json.loads((WORK / "experiments_M20/M20_tables.json").read_text(encoding="utf8"))
M20_APP = json.loads((WORK / "experiments_M20/M20_supp_tables.json").read_text(encoding="utf8"))
SCALING = json.loads((ROOT / "scaling_M21.json").read_text(encoding="utf8"))


def table(number, caption, headers, rows):
    return {"number": number, "caption": caption, "headers": headers, "rows": rows}


def markdown(item):
    caption = f"Table {item['number']}. {item['caption']}" if "number" in item else item["caption"]
    lines = [caption, "", "| " + " | ".join(item["headers"]) + " |",
             "|" + "|".join("---" for _ in item["headers"]) + "|"]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in item["rows"])
    return "\n".join(lines)


def main():
    main_tables = json.loads(json.dumps(M20_MAIN))
    main_tables[0], main_tables[1] = main_tables[1], main_tables[0]
    main_tables[0]["number"], main_tables[1]["number"] = 1, 2
    main_tables[0]["headers"][3] = "Decisions revised"
    main_tables[0]["rows"][0][4] = "No explicit fixation rule"
    main_tables[0]["rows"][1][4] = "Partial baseline protection"
    main_tables[4]["caption"] += " The km/completed column is mean distance divided by mean completions."
    main_tables[6]["caption"] = ("Policy-known bound study. The integer-second work cap equals the published "
                                 "policy-known bound; no realized-work upper envelope is used.")
    for row in main_tables[1]["rows"]:
        if row[0] == "M20 role":
            row[0] = "Evidence role"
            row[1] = "Causal repair-policy evidence"
            row[2] = "Technical execution and compiler verification in Appendices C and H"
    case_rows = [
        ["Aircraft types", "A319/A320/A321/E195", "A320", "A319/A320/A321/E195"],
        ["Arrival mode", "tow-in", "taxi-in", "tow-in"],
        ["Stands / flights", "16 / 16", "10 / 10", "120 / 120"],
        ["Initial parked aircraft", "8", "8", "100"],
        ["Peak active aircraft", "16", "10", "119"],
        ["Registered GSE", "144", "90", "1,080"],
        ["Crews per category", "4", "3", "30"],
        ["Reference turn radius", "25 m", "15 m", "25 m"],
        ["Completed flight cycles", "16", "10", "120"],
        ["Completed tasks", "192", "120", "1,440"],
        ["Events", "1,076", "634", "7,672"],
        ["Audited intervals", "41,004", "18,534", "285,423"],
        ["Detected checked body overlaps", "0", "0", "0"],
    ]
    main_tables.append(table(10, "Configuration B diagnostic case inputs and outcomes. Multiple inputs change together; the cases are not performance comparisons.",
                             ["Metric", "Mixed16 laboratory", "Mapped10 Tianjin", "Capacity120 stress case"], case_rows))
    scale_rows = []
    for n in SCALING["design"]["sizes"]:
        item = SCALING["by_size"][str(n)]
        scale_rows.append([
            str(n), f"{item['runtime_s']['p50']:.2f} / {item['runtime_s']['p95']:.2f}",
            f"{item['peak_queue_length']['p50']:.1f} / {item['peak_queue_length']['p95']:.1f}",
            f"{item['peak_dynamic_intervals']['p50']:.0f} / {item['peak_dynamic_intervals']['p95']:.0f}",
            f"{item['process_peak_rss_mb']['p50']:.1f} / {item['process_peak_rss_mb']['p95']:.1f}",
            f"{item['completed']['mean']:.2f}", f"{item['censored']['mean']:.2f}",
            f"{item['JH_h6']['mean']:.2f}", f"{item['repair_acceptance_rate']*100:.2f}%",
            f"{item['repair_fallback_rate']*100:.2f}%",
        ])
    main_tables.append(table(11, "Repair-enabled scaling on four stands. Each size has ten disjoint seed bundles, four cells and two methods (80 runs). Values are p50/p95 unless marked as means.",
                             ["Flights", "Runtime p50/p95 (s)", "Peak queue p50/p95", "Peak intervals p50/p95", "RSS p50/p95 (MB)", "Completed mean", "Censored mean", "J_H mean (min)", "Acceptance", "Fallback"], scale_rows))

    s1 = json.loads(json.dumps(M20_APP[0]))
    s1["caption"] = ("Table S1. Task specification for Configuration A. For nonpassenger tasks, nominal input m "
                     "is the first-stage base work in seconds before class and mapped-passenger rescaling. "
                     "Pred refers to service-complete precedence; zones remain reserved from service start through physical return.")
    s2 = json.loads(json.dumps(M20_APP[1]))
    s2["caption"] = "Table S2. Configuration A experiment matrix. The policy-bound studies use no realized-work reservation upper envelope."
    for row in s2["rows"]:
        if row[0] == "Transfer (post-protocol)": row[0] = "Disjoint-seed transfer (post-protocol)"
        if row[0] == "Nominal longest-path key": row[0] = "Nominal-longest-path release key"
        if row[0] == "Resource holds": row[0] = "Resource-hold intervention"
    s3 = json.loads(json.dumps(M20_APP[5]))
    s3["caption"] = "Table S3. Fixed-rule ranking and bounded-search settings. Keys are compared lexicographically, with candidate identity breaking final ties."
    for row in s3["rows"]:
        if row[0] == "FIFO": row[1] = "ready_time (first base-proposal timestamp), service_start, deadline, identity"
        if row[0] == "FIFO-release": row[1] = "r_f + L_i (flight release plus nominal longest-path offset), service_start, deadline, identity"
        if row[0] == "Critical slack":
            row[1] = ("deadline − service_start − remaining nominal critical-path duration; "
                      "computed from task i through its descendants")
        if row[0] == "Repaired rule":
            row[1] = "same ranking; completion-conditioned suffix repair revises own remaining suffix on observed completion"
    s4 = json.loads(json.dumps(M20_APP[16]))
    s4["caption"] = ("Table S4. Retained-study cell heterogeneity. The one-vehicle stress cell exceeds the "
                     "prespecified delay margin, so the equal-cell estimand does not satisfy non-inferiority in every cell.")
    s5 = table(5, "Minimum operational calibration schema. All timestamps use a declared time zone and synchronized clock source; identifiers are pseudonymized before release.",
        ["Field group", "Required fields", "Unit / format", "Quality rule"], [
            ["Flight and stand", "flight_id, airport_code, stand_id, aircraft_type, scheduled_on_block, actual_on_block, actual_off_block, actual_takeoff", "ISO 8601 with zone", "one row per flight; off-block ≥ on-block; missingness flagged"],
            ["Task event", "task_id, flight_id, task_type, service_start, service_end, dispatch_time, trip_return_time", "seconds from synchronized epoch", "service_end ≥ service_start; trip_return ≥ service_end"],
            ["Resource", "vehicle_id, vehicle_type, crew_id, crew_type, home_node, assigned_stand", "pseudonymous IDs", "stable many-to-one mapping; no personal names"],
            ["Unavailability", "resource_id, unavailable_start, unavailable_end, reason_code, planned_flag", "interval + code", "nonnegative duration; planned and unplanned separated"],
            ["Geometry and procedure", "layout_version, node_version, service_interface_id, procedure_version, source_hash", "version + SHA-256", "approved layout and procedure versions only"],
            ["Data provenance", "source_system, extraction_time, license_or_approval, deidentification_method", "text + timestamp", "written authorization and audit trail required"],
        ])
    s5.pop("number", None)
    s5["caption"] = "Table S5. " + s5["caption"]
    appendix = [s1, s2, s3, s4, s5]

    if len(main_tables) != 11 or len(appendix) != 5:
        raise RuntimeError((len(main_tables), len(appendix)))
    (ROOT / "M21_tables.json").write_text(json.dumps(main_tables, ensure_ascii=False, indent=2), encoding="utf8")
    (ROOT / "M21_appendix_tables.json").write_text(json.dumps(appendix, ensure_ascii=False, indent=2), encoding="utf8")
    (ROOT / "M21_tables.md").write_text("\n\n".join(markdown(item) for item in main_tables) + "\n", encoding="utf8")
    (ROOT / "M21_appendix_tables.md").write_text("\n\n".join(markdown(item) for item in appendix) + "\n", encoding="utf8")
    print(json.dumps({"main_tables": len(main_tables), "appendix_tables": len(appendix)}, indent=2))


if __name__ == "__main__":
    main()
