"""Per-layer exactness and stage timing for the source-layer compiler.

Adds the definitions that the M15 review found missing: the normalization
rule, the per-layer hash comparison, the nine-category/eight-height derivation,
and a stage decomposition of one full 312-layer pass.
"""
from __future__ import annotations
import csv, hashlib, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'compiler'
OUT = Path(__file__).resolve().parent / 'compiler_M20'
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'system' / 'vendor_py'))
sys.path.insert(0, str(ROOT / 'system' / 'model'))
sys.path.insert(0, str(ROOT))
import numpy as np
import shapely
from full_ops import assets
from vectorized_layers import compile_layer

CATS = ['safety', 'bus', 'belt', 'fuel', 'catering', 'cleaning', 'water', 'tug', 'stairs']


def wkb_hash(value):
    wkb = shapely.to_wkb(shapely.normalize(value), byte_order=1)
    h = hashlib.sha256()
    h.update(len(wkb).to_bytes(8, 'little'))
    h.update(wkb)
    return h.hexdigest(), len(wkb)


def timed_batch(triangles, height):
    t = [0.0] * 7
    height = float(height)
    mark = time.perf_counter()
    triangles = np.asarray(triangles)
    keep = triangles[:, :, 1].min(axis=1) <= height + 1e-9
    triangles = triangles[keep]
    t[0] = time.perf_counter() - mark
    mark = time.perf_counter()
    inside = triangles[:, :, 1] <= height + 1e-10
    codes = (inside * np.array([1, 2, 4])).sum(axis=1)
    t[1] = time.perf_counter() - mark
    polygons = np.empty(len(triangles), dtype=object)
    polygons[:] = None
    for code in range(1, 8):
        index = np.flatnonzero(codes == code)
        if not len(index):
            continue
        selected = triangles[index]
        mark = time.perf_counter()
        points = []
        for edge in range(3):
            nxt = (edge + 1) % 3
            a, b = selected[:, edge], selected[:, nxt]
            ina, inb = bool(code & (1 << edge)), bool(code & (1 << nxt))
            if ina:
                points.append(a)
            if ina != inb:
                fraction = (height - a[:, 1]) / (b[:, 1] - a[:, 1])
                points.append(a + (b - a) * fraction[:, None])
        coordinates = np.stack(points, axis=1)[:, :, [0, 2]]
        t[2] += time.perf_counter() - mark
        mark = time.perf_counter()
        batch = shapely.polygons(coordinates)
        t[3] += time.perf_counter() - mark
        mark = time.perf_counter()
        valid = shapely.is_valid(batch)
        if not valid.all():
            batch[~valid] = shapely.make_valid(batch[~valid])
        t[4] += time.perf_counter() - mark
        polygons[index] = batch
    mark = time.perf_counter()
    nonempty = np.flatnonzero(codes > 0)
    polygons = polygons[nonempty]
    polygons = polygons[shapely.area(polygons) > 1e-10]
    t[5] = time.perf_counter() - mark
    mark = time.perf_counter()
    value = shapely.union_all(polygons) if len(polygons) else shapely.Polygon()
    t[6] = time.perf_counter() - mark
    return value, t


def main():
    manifest = json.loads((ROOT / 'system/web/assets/aircraft/manifest.json').read_text(encoding='utf8'))['aircraft']
    models = json.loads((ROOT / 'system/web/assets/models/manifest.json').read_text(encoding='utf8'))['models']
    heights = sorted({round(float(models.get(c, {}).get('dimensions_m', {}).get('height', 3.0)) + 0.15, 3) for c in CATS})
    types = sorted(manifest)
    jobs = [(t, h) for t in types for h in heights]
    meshes = {t: assets.source_mesh(t).triangles for t in types}
    triangle_counts = {t: int(len(v)) for t, v in meshes.items()}
    total_triangles = sum(triangle_counts[t] for t, h in jobs)
    rows = []
    stage_totals = [0.0] * 7
    canonical = hashlib.sha256()
    scalar_start = time.perf_counter()
    scalar_values = [assets.low_aircraft_shape.__wrapped__(t, h) for t, h in jobs]
    scalar_seconds = time.perf_counter() - scalar_start
    batch_start = time.perf_counter()
    for (t, h), scalar in zip(jobs, scalar_values):
        value, stages = timed_batch(meshes[t], h)
        batch_seconds = time.perf_counter()
        scalar_hash, scalar_bytes = wkb_hash(scalar)
        batch_hash, batch_bytes = wkb_hash(value)
        wkb = shapely.to_wkb(shapely.normalize(value), byte_order=1)
        canonical.update(len(wkb).to_bytes(8, 'little'))
        canonical.update(wkb)
        for i in range(7):
            stage_totals[i] += stages[i]
        rows.append(dict(type=t, height=h, triangles=triangle_counts[t],
                         scalar_hash=scalar_hash, batch_hash=batch_hash,
                         equal=scalar_hash == batch_hash, wkb_bytes=scalar_bytes))
    total_batch_seconds = time.perf_counter() - batch_start
    with (OUT / 'compiler_layer_hashes.csv').open('w', newline='', encoding='utf8') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = dict(
        normalization='For every layer geometry and for the union, shapely.normalize(value) is serialized with shapely.to_wkb(..., byte_order=1) (little-endian OGC WKB). The SHA256 input is an 8-byte little-endian length followed by the WKB bytes. Geometries are compared after this normalization; ring start, ring orientation and component order therefore do not affect the hash.',
        categories=CATS,
        category_heights={c: round(float(models.get(c, {}).get('dimensions_m', {}).get('height', 3.0)) + 0.15, 3) for c in CATS},
        unique_heights_m=heights,
        n_types=len(types), n_layers=len(jobs), total_triangle_inputs=total_triangles,
        triangle_counts=triangle_counts,
        all_layer_hashes_equal=all(r['equal'] for r in rows),
        n_equal=sum(r['equal'] for r in rows),
        complete_workload_hash=canonical.hexdigest(),
        scalar_seconds=scalar_seconds, batched_seconds=total_batch_seconds,
        stage_seconds=dict(screen=stage_totals[0], classify=stage_totals[1], clip=stage_totals[2],
                           polygons=stage_totals[3], validity=stage_totals[4], area_filter=stage_totals[5],
                           union=stage_totals[6]),
        stage_share={k: v / total_batch_seconds for k, v in zip(['screen', 'classify', 'clip', 'polygons', 'validity', 'area_filter', 'union'], stage_totals)},
        environment=dict(python=sys.version.split()[0], shapely=shapely.__version__, geos=shapely.geos_version_string,
                         numpy=np.__version__),
        note='Stage timing wraps one sequential 312-layer pass and is descriptive; it is not a threaded speedup measurement.',
    )
    (OUT / 'compiler_layer_stage_report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps({k: report[k] for k in ['n_types', 'n_layers', 'total_triangle_inputs', 'n_equal', 'all_layer_hashes_equal', 'scalar_seconds', 'batched_seconds', 'stage_share']}, indent=2))


if __name__ == '__main__':
    main()