"""GPS acquisition policy, ping filtering, and trip statistics.

Pure logic lives in module-level functions (fully unit-tested, no I/O).
LocationService wraps sampling decisions for the Live Ride view.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.utils.geo import haversine

# Sampling policy (spec section 7).
SAMPLING_MOVING_S = 5.0  # faster than 5 km/h
SAMPLING_STATIONARY_S = 30.0  # slower or stationary
SAMPLING_BACKGROUND_S = 15.0  # screen off / backgrounded

SPEED_MOVING_THRESHOLD_MS = 5.0 / 3.6  # 5 km/h in m/s
MAX_ACCEPTABLE_ACCURACY_M = 50.0
MAX_PLAUSIBLE_SPEED_MS = 300.0 / 3.6  # 300 km/h GPS-jump filter
MOVING_GAP_S = 300.0  # gaps longer than 5 min count as stopped time


@dataclass
class Ping:
    lat: float
    lng: float
    ts: datetime
    speed: float = 0.0
    heading: float = 0.0
    accuracy: float = 0.0


def should_accept_ping(ping: Ping, last_accepted: Ping | None) -> bool:
    """Apply spec filters: accuracy, GPS-jump, monotonic timestamps."""
    if ping.accuracy > MAX_ACCEPTABLE_ACCURACY_M:
        return False
    if last_accepted is not None:
        if ping.ts <= last_accepted.ts:
            return False
        dt = (ping.ts - last_accepted.ts).total_seconds()
        if dt > 0:
            dist = haversine(
                last_accepted.lat, last_accepted.lng, ping.lat, ping.lng
            )
            implied_speed = dist / dt
            if implied_speed > MAX_PLAUSIBLE_SPEED_MS:
                return False
    return True


def sampling_interval_s(speed_ms: float, background: bool = False) -> float:
    """Return how often to sample given current speed and app state."""
    if background:
        return SAMPLING_BACKGROUND_S
    if speed_ms > SPEED_MOVING_THRESHOLD_MS:
        return SAMPLING_MOVING_S
    return SAMPLING_STATIONARY_S


@dataclass
class TripStats:
    distance_m: float = 0.0
    moving_time_s: float = 0.0
    stopped_time_s: float = 0.0
    avg_speed_ms: float = 0.0
    max_speed_ms: float = 0.0


def compute_trip_stats(pings: list[Ping]) -> TripStats:
    """Haversine sum over accepted pings; gaps >5min count as stopped.

    Average speed = distance / moving time (not total time).
    Max speed from accepted pings only.
    """
    stats = TripStats()
    if len(pings) < 2:
        return stats
    ordered = sorted(pings, key=lambda p: p.ts)
    max_speed = 0.0
    for prev, cur in zip(ordered, ordered[1:], strict=False):
        dt = (cur.ts - prev.ts).total_seconds()
        if dt <= 0:
            continue
        dist = haversine(prev.lat, prev.lng, cur.lat, cur.lng)
        stats.distance_m += dist
        if dt > MOVING_GAP_S:
            stats.stopped_time_s += dt
        else:
            stats.moving_time_s += dt
        max_speed = max(max_speed, prev.speed, cur.speed)
    stats.max_speed_ms = max_speed
    if stats.moving_time_s > 0:
        stats.avg_speed_ms = stats.distance_m / stats.moving_time_s
    return stats


class LocationService:
    """Stateful per-ride GPS filter: holds last accepted ping."""

    def __init__(self) -> None:
        self._last: Ping | None = None
        self._accepted: list[Ping] = []

    def offer(self, ping: Ping) -> bool:
        """Return True if the ping was accepted (and recorded)."""
        if should_accept_ping(ping, self._last):
            self._last = ping
            self._accepted.append(ping)
            return True
        return False

    @property
    def accepted_pings(self) -> list[Ping]:
        return list(self._accepted)

    def stats(self) -> TripStats:
        return compute_trip_stats(self._accepted)

    def reset(self) -> None:
        self._last = None
        self._accepted = []
