"""Left-behind, stop-arrival, and SOS alert logic.

Pure functions (unit-tested, no I/O). Broadcasting is done by the
realtime service / views — this module only decides *when* to alert.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.utils.geo import haversine, point_to_polyline_progress

# Spec section 8 constants.
STOP_ARRIVAL_RADIUS_M = 150.0
STOP_ARRIVAL_DWELL_S = 60.0
STOP_DEPARTURE_RADIUS_M = 150.0
STOP_DEPARTURE_DWELL_S = 120.0
LEFT_BEHIND_GAP_M = 3000.0
LEFT_BEHIND_COOLDOWN_S = 300.0  # at most once per 5 min per rider


@dataclass
class RiderProgress:
    user_id: str
    display_name: str
    lat: float
    lng: float
    at_planned_stop: bool = False


@dataclass
class LeftBehindAlert:
    lagging_user_id: str
    lagging_name: str
    gap_m: float


class StopTracker:
    """Tracks dwell-inside-radius for one stop; call update() with each ping."""

    def __init__(self, stop_lat: float, stop_lng: float) -> None:
        self.stop_lat = stop_lat
        self.stop_lng = stop_lng
        self._inside_since: datetime | None = None
        self._outside_since: datetime | None = None
        self.arrived = False

    def update(self, lat: float, lng: float, now: datetime) -> str | None:
        """Return 'arrived' | 'departed' | None on state transitions."""
        dist = haversine(lat, lng, self.stop_lat, self.stop_lng)
        if dist <= STOP_ARRIVAL_RADIUS_M:
            self._outside_since = None
            if self._inside_since is None:
                self._inside_since = now
            dwell_s = (now - self._inside_since).total_seconds()
            if not self.arrived and dwell_s >= STOP_ARRIVAL_DWELL_S:
                self.arrived = True
                return "arrived"
        else:
            self._inside_since = None
            if self.arrived:
                if self._outside_since is None:
                    self._outside_since = now
                if (now - self._outside_since).total_seconds() >= STOP_DEPARTURE_DWELL_S:
                    self.arrived = False
                    self._outside_since = None
                    return "departed"
        return None


class LeftBehindDetector:
    """Progress-along-route comparison with per-rider cooldown."""

    def __init__(self) -> None:
        self._last_fired: dict[str, datetime] = {}

    def check(
        self,
        riders: list[RiderProgress],
        polyline: list[tuple[float, float]],
        now: datetime,
        total_route_m: float = 0.0,
    ) -> list[LeftBehindAlert]:
        """Return alerts for riders >3km behind the leader.

        Suppressed for riders at a planned stop; cooldown 5 min per rider.
        """
        if len(riders) < 2 or len(polyline) < 2:
            return []
        progress: dict[str, float] = {}
        for r in riders:
            frac, _ = point_to_polyline_progress(r.lat, r.lng, polyline)
            progress[r.user_id] = frac * total_route_m if total_route_m > 0 else frac
        leader_m = max(progress.values())
        alerts: list[LeftBehindAlert] = []
        for r in riders:
            if r.at_planned_stop:
                continue
            gap = leader_m - progress[r.user_id]
            if gap >= LEFT_BEHIND_GAP_M:
                last = self._last_fired.get(r.user_id)
                if last is None or (now - last).total_seconds() >= LEFT_BEHIND_COOLDOWN_S:
                    self._last_fired[r.user_id] = now
                    alerts.append(
                        LeftBehindAlert(
                            lagging_user_id=r.user_id,
                            lagging_name=r.display_name,
                            gap_m=gap,
                        )
                    )
        return alerts


def format_gap(m: float) -> str:
    if m >= 1000:
        return f"{m / 1000:.1f} km"
    return f"{m:.0f} m"


def left_behind_message(name: str, gap_m: float) -> str:
    return f"{name} has fallen {format_gap(gap_m)} behind the group!"


def is_stale(last_seen: datetime | None, now: datetime, threshold_s: float = 90.0) -> bool:
    if last_seen is None:
        return True
    return (now - last_seen).total_seconds() > threshold_s


def last_seen_label(last_seen: datetime | None, now: datetime) -> str:
    if last_seen is None:
        return "last seen never"
    secs = int((now - last_seen).total_seconds())
    if secs < 60:
        return f"last seen {secs}s ago"
    mins = secs // 60
    if mins < 60:
        return f"last seen {mins}m ago"
    return f"last seen {mins // 60}h ago"


def _utcnow() -> datetime:
    from datetime import UTC

    return datetime.now(UTC)
