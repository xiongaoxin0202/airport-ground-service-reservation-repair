"""Order-preserving batched source-face clipping for aircraft height layers.

The geometric definition and all tolerances match the retained M10 compiler.
No source mesh, aircraft dimension or collision clearance is simplified.
"""
from __future__ import annotations
import numpy as np
import shapely


def compile_layer(triangles, height):
    height = float(height)
    if not np.isfinite(height) or height < 0:
        raise ValueError("Layer height must be finite and nonnegative")
    triangles = np.asarray(triangles)
    keep = triangles[:, :, 1].min(axis=1) <= height + 1e-9
    triangles = triangles[keep]
    inside = triangles[:, :, 1] <= height + 1e-10
    codes = (inside * np.array([1, 2, 4])).sum(axis=1)
    polygons = np.empty(len(triangles), dtype=object)
    polygons[:] = None
    # Eight fixed masks replace a Python loop over every source face. The
    # append order is identical to the original edge-by-edge clipping loop.
    for code in range(1, 8):
        index = np.flatnonzero(codes == code)
        if not len(index):
            continue
        selected = triangles[index]
        points = []
        for edge in range(3):
            next_edge = (edge + 1) % 3
            a, b = selected[:, edge], selected[:, next_edge]
            ina, inb = bool(code & (1 << edge)), bool(code & (1 << next_edge))
            if ina:
                points.append(a)
            if ina != inb:
                fraction = (height - a[:, 1]) / (b[:, 1] - a[:, 1])
                points.append(a + (b - a) * fraction[:, None])
        coordinates = np.stack(points, axis=1)[:, :, [0, 2]]
        batch = shapely.polygons(coordinates)
        valid = shapely.is_valid(batch)
        if not valid.all():
            batch[~valid] = shapely.make_valid(batch[~valid])
        polygons[index] = batch
    nonempty = np.flatnonzero(codes > 0)
    polygons = polygons[nonempty]
    polygons = polygons[shapely.area(polygons) > 1e-10]
    return shapely.union_all(polygons) if len(polygons) else shapely.Polygon()
