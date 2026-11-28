"""Reproducible five-mode source-layer compiler benchmark for M20."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMPILER = ROOT.parent / "compiler"
OUT = ROOT / "compiler_M20"
sys.path.insert(0, str(COMPILER / "system" / "vendor_py"))
sys.path.insert(0, str(COMPILER / "system" / "model"))
sys.path.insert(0, str(COMPILER))
import numpy as np
import shapely
from full_ops import assets
from vectorized_layers import compile_layer

CATEGORIES = ["safety", "bus", "belt", "fuel", "catering", "cleaning", "water", "tug", "stairs"]
MODES = ["SCALAR", "BATCH_1", "BATCH_2", "BATCH_4", "BATCH_8"]
ORDER_SEED = 20261124
BLOCKS = 5


def wkb_hash(geometry):
    wkb = shapely.to_wkb(shapely.normalize(geometry), byte_order=1)
    digest = hashlib.sha256()
    digest.update(len(wkb).to_bytes(8, "little"))
    digest.update(wkb)
    return digest.hexdigest(), len(wkb)


def scalar_compile(triangles, height):
    height = float(height)
    if not np.isfinite(height) or height < 0:
        raise ValueError("Invalid height")
    triangles = np.asarray(triangles)
    polygons = []
    for triangle in triangles:
        if triangle[:, 1].min() > height + 1e-9:
            continue
        points = []
        for a, b in zip(triangle, np.roll(triangle, -1, axis=0)):
            inside_a = a[1] <= height + 1e-10
            inside_b = b[1] <= height + 1e-10
            if inside_a:
                points.append(a)
            if inside_a != inside_b:
                fraction = (height - a[1]) / (b[1] - a[1])
                points.append(a + (b - a) * fraction)
        if len(points) < 3:
            continue
        polygon = shapely.Polygon(np.asarray(points)[:, [0, 2]])
        if not polygon.is_valid:
            polygon = shapely.make_valid(polygon)
        if polygon.area > 1e-10:
            polygons.append(polygon)
    return shapely.union_all(polygons) if polygons else shapely.Polygon()


def run_mode(jobs, meshes, mode):
    if mode == "SCALAR":
        return [scalar_compile(meshes[typ], height) for typ, height in jobs]
    workers = int(mode.split("_")[1])
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda job: compile_layer(meshes[job[0]], job[1]), jobs))


def hash_workload(values):
    digest = hashlib.sha256()
    rows = []
    for (typ, height), geometry in zip(JOBS, values):
        layer_hash, wkb_bytes = wkb_hash(geometry)
        wkb = shapely.to_wkb(shapely.normalize(geometry), byte_order=1)
        digest.update(len(wkb).to_bytes(8, "little"))
        digest.update(wkb)
        rows.append(dict(type=typ, height=height, triangles=TRIANGLES[typ],
                         hash=layer_hash, wkb_bytes=wkb_bytes))
    return digest.hexdigest(), rows


def environment():
    cpu = platform.processor() or "unknown"
    cores = os.cpu_count()
    try:
        text = subprocess.check_output(
            ["wmic", "cpu", "get", "Name,NumberOfCores,NumberOfLogicalProcessors", "/format:list"],
            text=True, stderr=subprocess.DEVNULL, timeout=20)
        for line in text.splitlines():
            if line.startswith("Name="):
                cpu = line.split("=", 1)[1].strip()
    except Exception:
        pass
    try:
        power = subprocess.check_output(["powercfg", "/getactivescheme"], text=True,
                                        stderr=subprocess.DEVNULL, timeout=20).strip()
    except Exception:
        power = "unavailable"
    return dict(platform=platform.platform(), python=platform.python_version(), cpu=cpu,
                logical_cpus=cores, numpy=np.__version__, shapely=shapely.__version__,
                geos=shapely.geos_version_string, active_power_scheme=power,
                thread_environment="default; no affinity or thread-pool limits imposed",
                concurrent_workload="none during timed blocks")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((COMPILER / "system/web/assets/aircraft/manifest.json").read_text(encoding="utf8"))["aircraft"]
    models = json.loads((COMPILER / "system/web/assets/models/manifest.json").read_text(encoding="utf8"))["models"]
    heights = sorted({round(float(models.get(category, {}).get("dimensions_m", {}).get("height", 3.0)) + 0.15, 3)
                      for category in CATEGORIES})
    types = sorted(manifest)
    global JOBS, TRIANGLES
    JOBS = [(typ, height) for typ in types for height in heights]
    meshes = {typ: assets.source_mesh(typ).triangles for typ in types}
    TRIANGLES = {typ: len(mesh) for typ, mesh in meshes.items()}
    protocol = dict(version="M20-1", date="2026-11-24", order_seed=ORDER_SEED, blocks=BLOCKS,
                    modes=MODES, warmup="one complete untimed pass per mode",
                    timing="complete layer construction and thread-pool lifecycle; source loading and hashing excluded",
                    cache="no persistent height-layer cache; source meshes loaded once before timing",
                    semantics="normalized little-endian WKB with 8-byte length prefix and SHA256",
                    categories=CATEGORIES, unique_heights_m=heights,
                    n_types=len(types), n_layers=len(JOBS),
                    total_triangle_inputs=sum(TRIANGLES[typ] for typ, _ in JOBS))
    protocol_path = OUT / "protocol_M20.json"
    protocol_path.write_text(json.dumps(protocol, indent=2), encoding="utf8")
    rng = np.random.default_rng(ORDER_SEED)
    orders = [list(rng.permutation(MODES)) for _ in range(BLOCKS)]
    rows = []
    canonical_hash = None
    canonical_rows = None
    for mode in MODES:
        values = run_mode(JOBS, meshes, mode)
        complete_hash, hash_rows = hash_workload(values)
        if canonical_hash is None:
            canonical_hash, canonical_rows = complete_hash, hash_rows
        if complete_hash != canonical_hash:
            raise RuntimeError("Warmup semantic mismatch: " + mode)
        print("warmup", mode, round(time.perf_counter(), 3), flush=True)
    for block, order in enumerate(orders):
        for mode in order:
            started = time.perf_counter()
            values = run_mode(JOBS, meshes, mode)
            elapsed = time.perf_counter() - started
            complete_hash, _ = hash_workload(values)
            if complete_hash != canonical_hash:
                raise RuntimeError(f"Semantic mismatch in block {block} mode {mode}")
            rows.append(dict(block=block, mode=mode, elapsed_seconds=elapsed,
                             complete_layer_hash=complete_hash, semantic_equal=True))
            print(json.dumps({"block": block, "mode": mode, "seconds": round(elapsed, 4)}), flush=True)
    with (OUT / "layer_hashes_M20.csv").open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(canonical_rows[0]))
        writer.writeheader()
        writer.writerows(canonical_rows)
    summary = {}
    for mode in MODES:
        times = [row["elapsed_seconds"] for row in rows if row["mode"] == mode]
        summary[mode] = dict(median_seconds=float(np.median(times)), min_seconds=min(times), max_seconds=max(times))
    ratios = {}
    for mode in MODES[1:]:
        scalar_ratios, batch_ratios = [], []
        for block in range(BLOCKS):
            by_mode = {row["mode"]: row["elapsed_seconds"] for row in rows if row["block"] == block}
            scalar_ratios.append(by_mode["SCALAR"] / by_mode[mode])
            batch_ratios.append(by_mode["BATCH_1"] / by_mode[mode])
        ratios[mode] = dict(scalar_median=float(np.median(scalar_ratios)),
                            scalar_range=[min(scalar_ratios), max(scalar_ratios)],
                            batch1_median=float(np.median(batch_ratios)),
                            batch1_range=[min(batch_ratios), max(batch_ratios)])
    report = dict(passed=True, protocol=protocol, protocol_sha256=hashlib.sha256(protocol_path.read_bytes()).hexdigest(),
                  orders=orders, rows=rows, summary=summary, ratios=ratios,
                  complete_workload_hash=canonical_hash, all_layer_hashes_equal=True,
                  n_equal=len(canonical_rows), environment=environment(),
                  scope="single-host repeated local measurement; not independent hardware samples or end-to-end simulation speedup")
    (OUT / "benchmark_M20.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({"passed": True, "hash": canonical_hash, "summary": summary, "ratios": ratios}, indent=2))


if __name__ == "__main__":
    main()
