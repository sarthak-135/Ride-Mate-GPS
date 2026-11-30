"""Geospatial math — pure functions, no I/O, fully unit-tested.

Used by: distance travelled, GPS-jump filtering, stop-arrival detection,
progress-along-route (left-behind detection), and offline corridor sizing.
"""

import math

# Mean Earth radius in metres (IUGG value).
EARTH_RADIUS_M = 6_371_008.8


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two points in metres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def point_to_polyline_progress(
    lat: float, lng: float, polyline: list[tuple[float, float]]
) -> tuple[float, float]:
    """Locate a point along a route polyline.

    Args:
        lat, lng: the point to locate.
        polyline: route as [(lat, lng), ...] in order. Must be non-empty.

    Returns:
        (fraction, off_route_m):
        fraction — 0.0..1.0, how far along the route the closest point is.
        off_route_m — perpendicular distance in metres to that closest point.

    Raises:
        ValueError: if polyline is empty.
    """
    if not polyline:
        raise ValueError("polyline must contain at least one point")
    if len(polyline) == 1:
        return 0.0, haversine(lat, lng, polyline[0][0], polyline[0][1])

    total_m = 0.0
    best_fraction = 0.0
    best_off_m = math.inf

    for (lat_a, lng_a), (lat_b, lng_b) in zip(polyline, polyline[1:], strict=False):
        seg_m = haversine(lat_a, lng_a, lat_b, lng_b)
        seg_start_m = total_m
        total_m += seg_m

        # Local planar projection around the segment midpoint: accurate for
        # short route segments, and cheap. Work in metres, x = east, y = north.
        lat_mid = (lat_a + lat_b) / 2
        scale_x = math.cos(math.radians(lat_mid))
        ax = math.radians(lng_a) * scale_x * EARTH_RADIUS_M
        ay = math.radians(lat_a) * EARTH_RADIUS_M
        bx = math.radians(lng_b) * scale_x * EARTH_RADIUS_M
        by = math.radians(lat_b) * EARTH_RADIUS_M
        px = math.radians(lng) * scale_x * EARTH_RADIUS_M
        py = math.radians(lat) * EARTH_RADIUS_M

        dx, dy = bx - ax, by - ay
        seg_len_sq = dx * dx + dy * dy
        if seg_len_sq == 0:
            t = 0.0
        else:
            t = ((px - ax) * dx + (py - ay) * dy) / seg_len_sq
            t = max(0.0, min(1.0, t))

        cx, cy = ax + t * dx, ay + t * dy
        off_m = math.hypot(px - cx, py - cy)
        if off_m < best_off_m:
            best_off_m = off_m
            frac = t if seg_m == 0 else (seg_start_m + t * seg_m) / total_m
            best_fraction = frac

    return best_fraction, best_off_m
