"""Verify the threaded source-layer compiler in the unchanged full-cycle model.

Patches live module references only in this process. Original sources remain
unchanged. This check is not a matched whole-simulation speedup experiment.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import sys
import time

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "system"
sys.path.insert(0, str(SOURCE / "vendor_py"))
sys.path.insert(0, str(SOURCE / "model"))
sys.path.insert(0, str(HERE))
from full_ops import assets, reservations, audit
from full_ops.engine import run
from vectorized_layers import compile_layer


def semantic(result):
    value = dict(result)
    value.pop("runtime_seconds", None)
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode("utf8")).hexdigest()


def main():
    config = dict(capacity_mode="capacity_lab", n_stands=4, n_flights=4,
        initial_parked=2, horizon_seconds=18000, aircraft_types=["A319", "A320", "A321", "E195"],
        seed=2026103002, arrival_mode="taxi_in", service_duration_scale=1.0,
        vehicle_outage_probability=0.0, crew_per_category=1)
    # Configuration is fixed before either integration execution. The key set
    # is collected from baseline solely to compile exactly the required layers.
    (HERE / "integration_config.json").write_text(json.dumps(config, indent=2), encoding="utf8")
    original = assets.low_aircraft_shape
    requested = set()

    def record(typ, height):
        requested.add((typ, float(height)))
        return original(typ, height)

    def install(function):
        assets.low_aircraft_shape = function
        reservations.low_aircraft_shape = function
        audit.low_aircraft_shape = function

    original.cache_clear()
    assets._ports.cache_clear()
    install(record)
    baseline_started = time.perf_counter()
    baseline = run(config, workers=1)
    baseline_run_seconds = time.perf_counter() - baseline_started
    baseline_audit = audit.validate_result(baseline)
    keys = sorted(requested)
    meshes = {typ: assets.source_mesh(typ).triangles for typ, _ in keys}
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        geometries = list(pool.map(lambda key: compile_layer(meshes[key[0]], key[1]), keys))
    compilation_seconds = time.perf_counter() - started
    compiled = dict(zip(keys, geometries))
    misses = []

    def compiled_layer(typ, height):
        key = (typ, float(height))
        if key not in compiled:
            misses.append([typ, float(height)])
            compiled[key] = compile_layer(meshes[typ], height)
        return compiled[key]

    assets._ports.cache_clear()
    install(compiled_layer)
    optimized_started = time.perf_counter()
    optimized = run(config, workers=1)
    optimized_run_seconds = time.perf_counter() - optimized_started
    optimized_audit = audit.validate_result(optimized)
    report = dict(passed=semantic(baseline) == semantic(optimized) and baseline_audit["passed"]
        and optimized_audit["passed"] and baseline_audit == optimized_audit and not misses,
        scope="Runtime substitution integration verification, not whole-simulation speedup inference",
        config=config, unique_layer_keys=[[typ, height, height.hex()] for typ, height in keys],
        n_compiled_layers=len(keys), compilation_workers=8, compilation_seconds=compilation_seconds,
        baseline_run_seconds=baseline_run_seconds, optimized_run_seconds=optimized_run_seconds,
        compiled_total_seconds=compilation_seconds + optimized_run_seconds,
        compile_share_of_cold_rebuild=compilation_seconds / (compilation_seconds + optimized_run_seconds),
        unexpected_keys=misses, baseline_semantic_sha256=semantic(baseline),
        optimized_semantic_sha256=semantic(optimized),
        hash_scope="Complete exported object excluding measured runtime_seconds only",
        baseline_audit=baseline_audit, optimized_audit=optimized_audit,
        baseline_diagnostics=baseline["diagnostics"], optimized_diagnostics=optimized["diagnostics"],
        source_modified=False)
    (HERE / "layer_integration_verification.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
