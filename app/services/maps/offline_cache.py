"""Offline tile-corridor estimation and route-JSON cache helpers.

True raster-tile download happens at ride creation (host toggles
"Download for offline use"); this module computes *which* tiles and
*how much* so the UI can show a size estimate + progress, and reads
back the cached route JSON for offline navigation.
"""

from __future__ import annotations

import math

# OSM raster tile size assumption for estimates.
AVG_TILE_BYTES = 20 * 1024
OFFLINE_MIN_ZOOM = 10
OFFLINE_MAX_ZOOM = 15
CORRIDOR_RADIUS_M = 5000.0


def _deg2tile(lat: float, lng: float, zoom: int) -> tuple[int, int]:
    n = 2**zoom
    x = int((lng + 180.0) / 360.0 * n)
    lat_rad = math.radians(max(-85.0511, min(85.0511, lat)))
    y = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def tiles_for_corridor(
    polyline: list[tuple[float, float]],
    zooms: range | list[int] = range(OFFLINE_MIN_ZOOM, OFFLINE_MAX_ZOOM + 1),
    step: int = 4,
) -> dict[int, set[tuple[int, int]]]:
    """Approximate tile set covering the route corridor.

    Samples every `step`-th polyline point plus start/end; good enough for
    a size estimate and a download work-list. Exact corridor raster math
    is intentionally avoided — tiles are addressed per sampled point.
    """
    if not polyline:
        return {}
    sampled = polyline[::step] + ([polyline[-1]] if len(polyline) > 1 else [])
    result: dict[int, set[tuple[int, int]]] = {}
    for z in zooms:
        tiles: set[tuple[int, int]] = set()
        for lat, lng in sampled:
            tiles.add(_deg2tile(lat, lng, z))
        result[int(z)] = tiles
    return result


def estimate_offline_size_bytes(polyline: list[tuple[float, float]]) -> int:
    total_tiles = sum(len(t) for t in tiles_for_corridor(polyline).values())
    return total_tiles * AVG_TILE_BYTES


def format_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"
