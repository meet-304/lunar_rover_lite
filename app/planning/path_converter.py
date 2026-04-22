"""app/planning/path_converter.py"""
from __future__ import annotations
import math
from typing import List, Tuple
import numpy as np
from rasterio.transform import xy, rowcol

Pixel = Tuple[int, int]
LatLon = Tuple[float, float]


def pixels_to_latlon(path: List[Pixel], transform) -> List[LatLon]:
    return [tuple(map(float, xy(transform, rows=r, cols=c, offset="center")[::-1])) for r, c in path]


def latlon_to_pixels(path: List[LatLon], transform) -> List[Pixel]:
    return [(int(r), int(c)) for lat, lon in path for r, c in [rowcol(transform, xs=lon, ys=lat)]]


def rdp_simplify(path: List[Pixel], epsilon: float = 1.0) -> List[Pixel]:
    if len(path) <= 2:
        return list(path)
    start, end = np.array(path[0]), np.array(path[-1])
    line = end - start
    ll = np.linalg.norm(line)
    max_d, max_i = 0.0, 0
    for i in range(1, len(path)-1):
        pt = np.array(path[i])
        d = float(np.linalg.norm(pt - start)) if ll < 1e-9 else \
            float(np.linalg.norm(pt - (start + max(0, min(1, np.dot(pt-start, line)/ll**2))*line)))
        if d > max_d:
            max_d = d; max_i = i
    if max_d > epsilon:
        return rdp_simplify(path[:max_i+1], epsilon)[:-1] + rdp_simplify(path[max_i:], epsilon)
    return [path[0], path[-1]]


def smooth_path(path: List[Pixel], window: int = 5) -> List[Pixel]:
    if len(path) <= window:
        return list(path)
    k = np.ones(window) / window
    rows = np.convolve([p[0] for p in path], k, "same")
    cols = np.convolve([p[1] for p in path], k, "same")
    rows[0], rows[-1] = path[0][0], path[-1][0]
    cols[0], cols[-1] = path[0][1], path[-1][1]
    return [(int(round(r)), int(round(c))) for r, c in zip(rows, cols)]


def interpolate_path(path: List[Pixel], step_px: float = 2.0) -> List[Pixel]:
    if len(path) < 2:
        return list(path)
    result = [path[0]]
    for i in range(1, len(path)):
        r0, c0 = path[i-1]; r1, c1 = path[i]
        n = max(1, int(math.ceil(math.hypot(r1-r0, c1-c0) / step_px)))
        for k in range(1, n+1):
            t = k/n
            result.append((int(round(r0+t*(r1-r0))), int(round(c0+t*(c1-c0)))))
    return result
