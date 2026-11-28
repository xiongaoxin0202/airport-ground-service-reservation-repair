"""M21 repair-enabled scaling study: N=8/16/32/64, four stands.

Reuses M20's frozen base_config, outcomes and audit functions. Results are
isolated under experiments_M21/results_M21. Each run gets a fresh worker process
so the OS process high-water RSS read at simulation end is not contaminated by
a previous, larger job in a reused worker. Subsequent independent audits are
outside the RSS diagnostic's scope.
"""
from __future__ import annotations

import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import multiprocessing
import os
import random
import shutil
import statistics
import sys
import time
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
RUNTIME = WORK / "runtime"
M20 = WORK / "experiments_M20"
OUT = ROOT / "results_M21"
SIZES = (8, 16, 32, 64)
SEEDS = tuple(range(1900001, 1900011))
CELLS = tuple((fleet, condition) for fleet in (1, 2) for condition in ("nominal", "stress"))
METHODS = ("FIFO", "REPAIR_FIFO")
AUDIT_NAMES = ("body", "resource", "zone", "record", "reservation", "geometry", "finite")


def setup_paths():
    sys.path[:0] = [str(RUNTIME / "vendor_py"), str(M20), str(RUNTIME), str(RUNTIME / "model")]
    sys.dont_write_bytecode = True


def make_jobs():
    setup_paths()
    from run_studies_m20 import base_config
    jobs = []
    for n_flights in SIZES:
        for seed in SEEDS:
            for fleet, condition in CELLS:
                for method in METHODS:
                    config = base_config(seed, fleet, condition, stands=4, level=1.7)
                    config["n_flights"] = n_flights
                    # Explicitly pin the M21 design, rather than relying on a
                    # future M20 default changing underneath this campaign.
                    assert config["work_clip_multiplier"] == 1.7
                    assert config["service_bound_multiplier"] == 1.7
                    assert config["reservation_policy"] == "nominal_bound"
                    jobs.append(dict(
                        id=f"M21_N{n_flights}_S{seed}_F{fleet}_{condition}_{method}",
                        n_flights=n_flights, seed=seed, fleet=fleet,
                        condition=condition, method=method, config=config,
                    ))
    # Stable shuffled dispatch order avoids assigning all large cold-start jobs
    # to one point in the campaign. Every size/seed/cell/method occurs once.
    random.Random(20261125).shuffle(jobs)
    return jobs


def worker_init():
    sys.dont_write_bytecode = True
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    setup_paths()


def json_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def raw_write(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    tmp.replace(path)


def run_job(job):
    from adaptive_engine import CompletionRepairSimulator
    from body_audit import validate_result
    from safe_apron.engine import Simulator
    from run_studies_m20 import (certificate_audit, finite_audit, geometry_audit,
                                 outcomes, reservation_audit, resource_audit, zone_audit)

    row_path = OUT / "rows" / (job["id"] + ".json")
    raw_path = OUT / "raw" / (job["id"] + ".json.gz")
    if row_path.exists() and raw_path.exists():
        return json.loads(row_path.read_text(encoding="utf8"))

    started = time.perf_counter()
    result = None
    audits = {}
    try:
        cls = CompletionRepairSimulator if job["method"] == "REPAIR_FIFO" else Simulator
        simulator = cls(copy.deepcopy(job["config"]), "FIFO", 1)
        build_s = time.perf_counter() - started
        result = simulator.run()
        runtime_s = float(result["runtime_seconds"])
        audit_started = time.perf_counter()
        finite = finite_audit(result)
        audits = {
            "body": validate_result(result),
            "resource": resource_audit(result),
            "zone": zone_audit(result),
            "record": certificate_audit(result),
            "reservation": reservation_audit(result),
            "geometry": geometry_audit(result),
            "finite": dict(passed=not finite, issues=finite),
        }
        result["M21_audits"] = audits
        audit_s = time.perf_counter() - audit_started
        wall_total_s = time.perf_counter() - started
        passed = all(audits[name]["passed"] for name in AUDIT_NAMES)
        # Retain every raw result, including an audit failure.
        raw_write(raw_path, result)
        if not passed:
            failed = {name: audits[name] for name in AUDIT_NAMES if not audits[name]["passed"]}
            raise RuntimeError("Audit failed: " + json.dumps(failed, ensure_ascii=False)[:4000])

        row = dict(
            id=job["id"], study="M21", status="success", method=job["method"],
            n_flights=job["n_flights"], seed=job["seed"], fleet=job["fleet"],
            condition=job["condition"], n_stands=job["config"]["n_stands"],
            lambda_bound=1.7, work_cap=1.7, bound=1.7,
            reservation_policy="nominal_bound", build_s=build_s, runtime_s=runtime_s,
            audit_s=audit_s, wall_total_s=wall_total_s, worker_pid=os.getpid(),
            rejection_reasons=result.get("adaptive_reservation_audit", {}).get("rejection_reasons", {}),
            **{name + "_audit": audits[name]["passed"] for name in AUDIT_NAMES},
            repair_fallback=row_fallback(result),
        )
        row.update(outcomes(result))
        diagnostics = result["diagnostics"]
        for name in ("peak_queue_length", "peak_dynamic_intervals", "final_dynamic_intervals",
                     "candidate_proposals", "process_peak_rss_mb", "process_peak_rss_source",
                     "completed_flights", "censored_flights", "decision_count"):
            row[name] = diagnostics[name]
        row["JH"] = row["JH_h6"]
        row["raw"] = str(raw_path.relative_to(ROOT))
        row["raw_sha256"] = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        json_write(row_path, row)
        return row
    except Exception as exc:
        failure = dict(id=job["id"], study="M21", status="failed", job=job,
                       worker_pid=os.getpid(), elapsed_s=time.perf_counter() - started,
                       error=str(exc), traceback=traceback.format_exc(), audits=audits,
                       raw_retained=raw_path.exists())
        json_write(OUT / "failures" / (job["id"] + ".json"), failure)
        raise


def row_fallback(result):
    audit = result.get("adaptive_reservation_audit", {})
    return max(0, int(audit.get("attempts", 0)) - int(audit.get("accepted_repairs", 0)))


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    position = (len(ordered) - 1) * q
    lo, hi = math.floor(position), math.ceil(position)
    return ordered[lo] if lo == hi else ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def stats(values):
    values = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not values:
        return dict(n=0, p50=None, p95=None, mean=None, min=None, max=None)
    return dict(n=len(values), p50=percentile(values, .50), p95=percentile(values, .95),
                mean=statistics.fmean(values), min=min(values), max=max(values))


def ratio(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator not in (None, 0) else None


def slope(points):
    """OLS slope against log2(N); returns null unless all four sizes are present."""
    usable = [(math.log2(float(p["n_flights"])), float(p["value"]))
              for p in points if p.get("value") is not None and p["value"] > 0]
    if len(usable) != 4:
        return None
    xs, ys = zip(*usable)
    xm, ym = statistics.fmean(xs), statistics.fmean(ys)
    denom = sum((x - xm) ** 2 for x in xs)
    return sum((x - xm) * (y - ym) for x, y in usable) / denom if denom else None


def summarize(rows, expected):
    attempts = sum(int(r.get("repair_attempts", 0)) for r in rows)
    accepted = sum(int(r.get("repair_accepted", 0)) for r in rows)
    fallback = sum(int(r.get("repair_fallback", 0)) for r in rows)
    reasons = Counter()
    for r in rows:
        for reason, count in r.get("rejection_reasons", {}).items():
            reasons[reason] += int(count)
    return dict(
        expected_runs=expected, successful_runs=len(rows), failed_runs=expected - len(rows),
        all_audits_pass=bool(rows) and all(all(r[name + "_audit"] for name in AUDIT_NAMES) for r in rows),
        runtime_s=stats(r["runtime_s"] for r in rows),
        wall_total_s=stats(r["wall_total_s"] for r in rows),
        build_s=stats(r["build_s"] for r in rows), audit_s=stats(r["audit_s"] for r in rows),
        peak_queue_length=stats(r["peak_queue_length"] for r in rows),
        peak_dynamic_intervals=stats(r["peak_dynamic_intervals"] for r in rows),
        final_dynamic_intervals=stats(r["final_dynamic_intervals"] for r in rows),
        candidate_proposals=stats(r["candidate_proposals"] for r in rows),
        process_peak_rss_mb=stats(r["process_peak_rss_mb"] for r in rows),
        completed=stats(r["completed"] for r in rows), censored=stats(r["censored"] for r in rows),
        JH_h6=stats(r["JH_h6"] for r in rows),
        repair_attempts=attempts, repair_accepted=accepted, repair_fallback=fallback,
        repair_acceptance_rate=ratio(accepted, attempts),
        repair_fallback_rate=ratio(fallback, attempts) if attempts else 0.0,
        repair_rejection_reasons=dict(sorted(reasons.items())),
        completed_total=sum(int(r["completed"]) for r in rows),
        censored_total=sum(int(r["censored"]) for r in rows),
        all_flights_completed=bool(rows) and all(r["completed"] == r["n_flights"] for r in rows),
    )


def scale_slopes(by_size):
    metrics = ("runtime_s", "wall_total_s", "peak_queue_length", "peak_dynamic_intervals",
               "process_peak_rss_mb", "completed", "JH_h6")
    return {metric: dict(
        log2_ols_slope=slope([dict(n_flights=n, value=by_size[n][metric]["p50"])
                              for n in SIZES if n in by_size]),
        endpoint_ratio_64_over_8=ratio(by_size.get(64, {}).get(metric, {}).get("p50"),
                                      by_size.get(8, {}).get(metric, {}).get("p50")),
        per_scale_p50={str(n): by_size[n][metric]["p50"] for n in SIZES if n in by_size},
    ) for metric in metrics}


def load_rows():
    rows = []
    for path in sorted((OUT / "rows").glob("*.json")):
        row = json.loads(path.read_text(encoding="utf8"))
        # Backward-compatible enrichment for rows completed before the runner
        # exported rejection reasons and the corrected lambda_bound field name.
        changed = row.pop("lambda_per_hour", None) is not None
        if "lambda_bound" not in row:
            row["lambda_bound"] = 1.7
            changed = True
        if "rejection_reasons" not in row:
            raw_path = ROOT / row["raw"]
            with gzip.open(raw_path, "rt", encoding="utf8") as stream:
                raw = json.load(stream)
            row["rejection_reasons"] = raw.get("adaptive_reservation_audit", {}).get("rejection_reasons", {})
            changed = True
        if changed:
            json_write(path, row)
        rows.append(row)
    return rows


def analyze(manifest):
    rows = load_rows()
    failures = [json.loads(p.read_text(encoding="utf8")) for p in sorted((OUT / "failures").glob("*.json"))]
    by_size, by_size_method, by_cell = {}, {}, {}
    for n in SIZES:
        current = [r for r in rows if r["n_flights"] == n]
        by_size[n] = summarize(current, 80)
        for method in METHODS:
            selected = [r for r in current if r["method"] == method]
            by_size_method[f"{n}:{method}"] = summarize(selected, 40)
        for fleet, condition in CELLS:
            for method in METHODS:
                key = f"{n}:F{fleet}:{condition}:{method}"
                by_cell[key] = summarize([r for r in current if r["fleet"] == fleet
                                          and r["condition"] == condition and r["method"] == method], 10)
    by_method = {method: summarize([r for r in rows if r["method"] == method], 160)
                 for method in METHODS}
    overall = summarize(rows, 320)
    slopes = dict(
        pooled=scale_slopes(by_size),
        by_method={method: scale_slopes({n: by_size_method[f"{n}:{method}"] for n in SIZES})
                   for method in METHODS},
        by_cell={cell: scale_slopes({n: by_cell[f"{n}:{cell}"] for n in SIZES})
                 for fleet, condition in CELLS for method in METHODS
                 for cell in (f"F{fleet}:{condition}:{method}",)},
    )
    n64 = by_size.get(64, summarize([], 80))
    feasible = (n64["successful_runs"] == 80 and n64["failed_runs"] == 0 and n64["all_audits_pass"])
    feasibility = dict(
        n_flights=64, n_stands=4, audited_simulation_feasible=feasible,
        successful_runs=n64["successful_runs"], expected_runs=80,
        all_audits_pass=n64["all_audits_pass"], all_flights_completed=n64["all_flights_completed"],
        completed=n64["completed"], censored=n64["censored"], JH_h6=n64["JH_h6"],
        runtime_s=n64["runtime_s"], peak_dynamic_intervals=n64["peak_dynamic_intervals"],
        peak_queue_length=n64["peak_queue_length"], process_peak_rss_mb=n64["process_peak_rss_mb"],
        statement=("64-flight construction is feasible for audited simulation; this does not imply full completion."
                   if feasible else "64-flight audited-simulation feasibility is not established because runs or audits failed."),
    )
    design = dict(
        sizes=list(SIZES), n_stands=4, seeds=list(SEEDS), seed_policy="same ten M21-only seeds reused at each N; disjoint from M20",
        cells=[dict(fleet=f, condition=c) for f, c in CELLS], methods=list(METHODS),
        runs_per_scale=80, total_runs=320, lambda_bound=1.7,
        lambda_definition="service-bound multiplier; work cap equals this bound, not an arrival rate",
        arrival_window_seconds=dict(nominal=900, stress=450),
        visibility_speed_factor=dict(nominal=1.0, stress=.65),
        work_cap="bound=1.7", reservation_policy="policy-known nominal_bound",
        worker_isolation="one fresh spawned process per run; 12 concurrent workers",
        runtime_definition="runtime_s is engine loop time; wall_total_s includes construction and audits",
        rss_definition="OS process high-water RSS/working set read at simulation end (POSIX ru_maxrss; Windows PeakWorkingSetSize); excludes subsequent audit allocations; fresh process per run",
        quantile_definition="linear interpolation at position (n-1)*q",
        slope_definition="OLS of per-size p50 against log2(N), N=8/16/32/64; exponent-like scaling coefficient",
        JH_definition="M20 outcomes JH_h6: mean total delay at the 6-hour evaluation horizon",
        fallback_definition="repair_attempts - repair_accepted; rejected repair retains original accepted suffix",
    )
    provenance = dict(
        runtime_files={str(p.relative_to(WORK)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (RUNTIME / "model/safe_apron/engine.py",
                                 RUNTIME / "model/safe_apron/geometry.py",
                                 RUNTIME / "adaptive_engine.py", Path(__file__))},
        reused_m20_files={str(p.relative_to(WORK)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in (M20 / "run_studies_m20.py", RUNTIME / "model/body_audit.py")},
        candidate_proposals_source="existing M20 diagnostics.candidate_proposals (no extra proposal instrumentation)",
    )
    validation_path = ROOT / "diagnostics_validation_M21.json"
    diagnostics_validation = json.loads(validation_path.read_text(encoding="utf8")) if validation_path.exists() else None
    return dict(design=design, manifest=manifest, overall=overall, by_method=by_method,
                by_size=by_size, by_size_method=by_size_method, by_cell=by_cell,
                scaling_slopes=slopes, feasibility_64_flight=feasibility,
                diagnostics_numerical_parity=diagnostics_validation,
                failures=failures, provenance=provenance)


def fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def pct(value):
    return "—" if value is None else f"{100 * value:.2f}%"


def report_markdown(analysis):
    d = analysis["design"]
    lines = [
        "# M21 repair-enabled scaling study", "",
        "## 设计", "",
        f"- N={', '.join(map(str, d['sizes']))}；固定 {d['n_stands']} stands；fleet=1/2 × nominal/stress；FIFO/REPAIR_FIFO。",
        f"- 每规模 10 seeds × 4 cells × 2 methods = 80 runs；总计 320。Seeds {d['seeds'][0]}–{d['seeds'][-1]}，仅用于 M21，与 M20 不重叠。",
        f"- λ={d['lambda_bound']}（服务界乘子）；work cap=bound=λ；policy-known `nominal_bound` reservation。",
        f"- 实际成功 {analysis['overall']['successful_runs']}，失败 {analysis['overall']['failed_runs']}；全部七项审计通过：{analysis['overall']['all_audits_pass']}。",
        "- runtime_s 为仿真循环时间；wall_total_s 含场景构建与审计。每个 run 使用独立子进程，RSS 为仿真结束时的进程峰值工作集，不含后续审计分配。",
        "- JH 使用 M20 的 JH_h6（6 小时评价域）；fallback = attempts−accepted，即拒绝 repair 并保留原已接受后缀。", "",
        "## 每规模汇总（两方法、四 cells 合并）", "",
        "| N | 成功 | runtime p50/p95 (s) | wall p50/p95 (s) | peak queue p50/p95 | peak dynamic p50/p95 | RSS p50/p95 (MB) | 完成数均值 | censored 均值 | JH 均值 | 接受率 | fallback率 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for n in SIZES:
        s = analysis["by_size"][n]
        lines.append(f"| {n} | {s['successful_runs']}/80 | {fmt(s['runtime_s']['p50'])}/{fmt(s['runtime_s']['p95'])} | "
                     f"{fmt(s['wall_total_s']['p50'])}/{fmt(s['wall_total_s']['p95'])} | "
                     f"{fmt(s['peak_queue_length']['p50'], 1)}/{fmt(s['peak_queue_length']['p95'], 1)} | "
                     f"{fmt(s['peak_dynamic_intervals']['p50'], 1)}/{fmt(s['peak_dynamic_intervals']['p95'], 1)} | "
                     f"{fmt(s['process_peak_rss_mb']['p50'], 1)}/{fmt(s['process_peak_rss_mb']['p95'], 1)} | "
                     f"{fmt(s['completed']['mean'], 2)} | {fmt(s['censored']['mean'], 2)} | {fmt(s['JH_h6']['mean'], 2)} | "
                     f"{pct(s['repair_acceptance_rate'])} | {pct(s['repair_fallback_rate'])} |")
    lines += ["", "## 分方法汇总", "",
              "| N | 方法 | runtime p50/p95 (s) | peak dynamic p50 | RSS p50 (MB) | 完成数均值 | JH 均值 | accepted/attempts | 接受率 | fallback率 |",
              "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for n in SIZES:
        for method in METHODS:
            s = analysis["by_size_method"][f"{n}:{method}"]
            lines.append(f"| {n} | {method} | {fmt(s['runtime_s']['p50'])}/{fmt(s['runtime_s']['p95'])} | "
                         f"{fmt(s['peak_dynamic_intervals']['p50'], 1)} | {fmt(s['process_peak_rss_mb']['p50'], 1)} | "
                         f"{fmt(s['completed']['mean'], 2)} | {fmt(s['JH_h6']['mean'], 2)} | "
                         f"{s['repair_accepted']}/{s['repair_attempts']} | {pct(s['repair_acceptance_rate'])} | {pct(s['repair_fallback_rate'])} |")
    lines += ["", "## 四 cells × 两方法明细", "",
              "| N | fleet | condition | 方法 | runtime p50/p95 (s) | peak queue p50 | peak dynamic p50 | RSS p50 (MB) | 完成数均值 | JH 均值 | 接受率 | fallback率 | 拒绝原因计数 |",
              "|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for n in SIZES:
        for fleet, condition in CELLS:
            for method in METHODS:
                key = f"{n}:F{fleet}:{condition}:{method}"
                s = analysis["by_cell"][key]
                lines.append(f"| {n} | {fleet} | {condition} | {method} | {fmt(s['runtime_s']['p50'])}/{fmt(s['runtime_s']['p95'])} | "
                             f"{fmt(s['peak_queue_length']['p50'], 1)} | {fmt(s['peak_dynamic_intervals']['p50'], 1)} | "
                             f"{fmt(s['process_peak_rss_mb']['p50'], 1)} | {fmt(s['completed']['mean'], 2)} | {fmt(s['JH_h6']['mean'], 2)} | "
                             f"{pct(s['repair_acceptance_rate'])} | {pct(s['repair_fallback_rate'])} | `{json.dumps(s['repair_rejection_reasons'], ensure_ascii=False)}` |")
    lines += ["", "## 规模斜率", "",
              "斜率定义为四个规模的 p50 对 log2(N) 的 OLS 系数；幂律 N^b 时约为 b，b>1 表示超线性。", "",
              "| 范围 | runtime 斜率 | wall 斜率 | peak queue 斜率 | peak dynamic 斜率 | RSS 斜率 | JH 斜率 |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    slope_groups = [("合并", analysis["scaling_slopes"]["pooled"])]
    slope_groups += [(m, analysis["scaling_slopes"]["by_method"][m]) for m in METHODS]
    for fleet, condition in CELLS:
        for method in METHODS:
            key = f"F{fleet}:{condition}:{method}"
            slope_groups.append((key, analysis["scaling_slopes"]["by_cell"][key]))
    for name, slopes in slope_groups:
        lines.append(f"| {name} | {fmt(slopes['runtime_s']['log2_ols_slope'])} | {fmt(slopes['wall_total_s']['log2_ols_slope'])} | "
                     f"{fmt(slopes['peak_queue_length']['log2_ols_slope'])} | {fmt(slopes['peak_dynamic_intervals']['log2_ols_slope'])} | "
                     f"{fmt(slopes['process_peak_rss_mb']['log2_ols_slope'])} | {fmt(slopes['JH_h6']['log2_ols_slope'])} |")
    pooled_runtime_slope = analysis["scaling_slopes"]["pooled"]["runtime_s"]["log2_ols_slope"]
    lines += ["", f"合并 runtime 的 log2 规模斜率为 {fmt(pooled_runtime_slope)}。该斜率是描述性结果，不能直接视为渐近复杂度：固定 4 stands 与 6 小时评价域会使大 N 的未完成/截断任务增加，候选提案和动态区间数未必随 N 单调增长。"]
    lines += ["", "## 64-flight 可行性", ""]
    f = analysis["feasibility_64_flight"]
    lines += [f"- **{f['statement']}**",
              f"- 成功 {f['successful_runs']}/80；七项审计全部通过：{f['all_audits_pass']}；所有 flight 均完成：{f['all_flights_completed']}。",
              f"- 完成数 p50/p95={fmt(f['completed']['p50'], 2)}/{fmt(f['completed']['p95'], 2)}，范围 {fmt(f['completed']['min'], 2)}–{fmt(f['completed']['max'], 2)}；censored 均值 {fmt(f['censored']['mean'], 2)}。",
              f"- JH_h6 均值 {fmt(f['JH_h6']['mean'], 2)} min；runtime p50/p95={fmt(f['runtime_s']['p50'])}/{fmt(f['runtime_s']['p95'])} s，最大 {fmt(f['runtime_s']['max'])} s。",
              f"- peak dynamic intervals 最大 {fmt(f['peak_dynamic_intervals']['max'], 1)}；peak queue 最大 {fmt(f['peak_queue_length']['max'], 1)}；进程 RSS 峰值最大 {fmt(f['process_peak_rss_mb']['max'], 1)} MB。", "",
              "## 失败记录", ""]
    if analysis["failures"]:
        for failure in analysis["failures"]:
            lines.append(f"- `{failure['id']}`: {failure['error']}")
    else:
        lines.append("无失败。")
    lines += ["", "## 文件与诊断说明", "",
              "- 每个 raw 均含 body/resource/zone/record/reservation/geometry/finite 审计明细；rows 含七项审计布尔值、repair accepted/attempts、拒绝原因、completed/censored、JH、runtime_s 和低开销诊断。",
              "- peak_queue_length 在每次入堆后更新；peak/final_dynamic_intervals 在每次区间插入后更新（当前索引不清理历史区间，因此常相等）。candidate_proposals 复用 M20 既有计数。",
              "- Windows 无 resource 模块，RSS 使用 GetProcessMemoryInfo.PeakWorkingSetSize；POSIX 使用 resource.getrusage(RUSAGE_SELF).ru_maxrss。",
              "- 诊断改动前后，8-flight 基线的 flights/tasks/vehicles/crews/assignments/events/reservations/final_state/physical_trajectories/kpis 逐字节一致；证据见 `diagnostics_validation_M21.json`。",
              "- 汇总：`analysis_M21.json`、`scaling_M21.json`；逐 run：`results_M21/rows/`、`results_M21/raw/`；失败：`results_M21/failures/`。", ""]
    return "\n".join(lines)


def write_csv(rows):
    fields = sorted({key for row in rows for key in row if key != "rejection_reasons"})
    with (OUT / "rows_M21.csv").open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--analyze-only", action="store_true", help="rebuild summaries without running simulations")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    setup_paths()
    if args.clean and OUT.exists():
        if args.analyze_only:
            parser.error("--clean cannot be combined with --analyze-only")
        if list((OUT / "failures").glob("*.json")):
            parser.error("--clean refuses to delete retained failure records; resume without --clean")
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    resumed_existing_runs = len(list((OUT / "rows").glob("*.json")))
    jobs = make_jobs()
    assert len(jobs) == 320
    started = time.perf_counter()
    rows, failures = [], []
    if not args.analyze_only:
        print(json.dumps(dict(study="M21", jobs=len(jobs), workers=args.workers,
                              fresh_process_per_run=True, clean=args.clean)), flush=True)
        context = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=args.workers, mp_context=context,
                                 initializer=worker_init, max_tasks_per_child=1) as pool:
            futures = {pool.submit(run_job, job): job for job in jobs}
            for future in as_completed(futures):
                job = futures[future]
                try:
                    rows.append(future.result())
                except Exception as exc:
                    failures.append(dict(id=job["id"], error=str(exc)))
                    print("FAIL", job["id"], str(exc)[:1000], flush=True)
                done = len(rows) + len(failures)
                if done % 10 == 0 or done == len(jobs):
                    print(json.dumps(dict(done=done, successful=len(rows), failed=len(failures),
                                          elapsed_s=round(time.perf_counter() - started, 1))), flush=True)
    rows = load_rows()
    write_csv(rows)
    manifest = dict(study="M21", planned_runs=len(jobs), successful_runs=len(rows),
                    failed_runs=sum(1 for p in (OUT / "failures").glob("*.json")),
                    workers=args.workers, fresh_process_per_run=True,
                    resumed_existing_runs=resumed_existing_runs,
                    elapsed_seconds=time.perf_counter() - started,
                    elapsed_scope="current invocation; per-run timings cover the entire resumed campaign",
                    campaign_status="complete" if len(rows) == 320 and not list((OUT / "failures").glob("*.json")) else "incomplete_or_failed",
                    clean=args.clean, analyze_only=args.analyze_only,
                    all_required_audits=list(AUDIT_NAMES),
                    work_cap_equals_bound=True, reservation_policy="nominal_bound")
    json_write(OUT / "manifest_M21.json", manifest)
    analysis = analyze(manifest)
    json_write(ROOT / "analysis_M21.json", analysis)
    scaling = dict(design=analysis["design"], overall=analysis["overall"],
                   by_method=analysis["by_method"], by_size=analysis["by_size"],
                   by_size_method=analysis["by_size_method"], by_cell=analysis["by_cell"],
                   scaling_slopes=analysis["scaling_slopes"],
                   feasibility_64_flight=analysis["feasibility_64_flight"],
                   diagnostics_numerical_parity=analysis["diagnostics_numerical_parity"],
                   failures=analysis["failures"], manifest=manifest)
    json_write(ROOT / "scaling_M21.json", scaling)
    (ROOT / "scaling_report.md").write_text(report_markdown(analysis), encoding="utf8")
    print(json.dumps(dict(successful=len(rows), failed=manifest["failed_runs"],
                          feasible_64=analysis["feasibility_64_flight"]["audited_simulation_feasible"],
                          outputs=[str(ROOT / "analysis_M21.json"), str(ROOT / "scaling_M21.json"),
                                   str(ROOT / "scaling_report.md")]), ensure_ascii=False), flush=True)
    if failures or len(rows) != 320:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
