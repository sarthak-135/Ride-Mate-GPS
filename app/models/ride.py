"""Ride, stop, and member data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

# Fixed distinguishable palette for up to 10 riders (per spec Section 6 & 10)
MARKER_COLOR_PALETTE = [
    "#FF5722",  # Deep Orange (Host)
    "#2196F3",  # Blue
    "#4CAF50",  # Green
    "#9C27B0",  # Purple
    "#FFC107",  # Amber
    "#00BCD4",  # Cyan
    "#E91E63",  # Pink
    "#8BC34A",  # Light Green
    "#3F51B5",  # Indigo
    "#009688",  # Teal
]


@dataclass
class RideStop:
    id: str
    ride_id: str
    seq: int
    name: str
    lat: float
    lng: float
    stop_type: str = "rest"  # rest, fuel, food, custom
    planned_halt_min: int = 15
    source: str = "manual"  # auto or manual
    reached_at: datetime | None = None
    departed_at: datetime | None = None

    @classmethod
    def from_dict(cls, data: dict) -> RideStop:
        return cls(
            id=data.get("id", ""),
            ride_id=data.get("ride_id", ""),
            seq=int(data.get("seq", 0)),
            name=data.get("name", "Stop"),
            lat=float(data.get("lat", 0.0)),
            lng=float(data.get("lng", 0.0)),
            stop_type=data.get("stop_type", "rest"),
            planned_halt_min=int(data.get("planned_halt_min", 15)),
            source=data.get("source", "manual"),
        )

    def to_dict(self) -> dict:
        return {
            "ride_id": self.ride_id,
            "seq": self.seq,
            "name": self.name,
            "lat": self.lat,
            "lng": self.lng,
            "stop_type": self.stop_type,
            "planned_halt_min": self.planned_halt_min,
            "source": self.source,
        }


@dataclass
class RideMember:
    id: str
    ride_id: str
    user_id: str
    role: str = "member"  # host or member
    marker_color: str = "#2196F3"
    joined_at: datetime | None = None
    left_at: datetime | None = None
    distance_covered_m: float = 0.0
    moving_time_s: float = 0.0
    stopped_time_s: float = 0.0
    avg_speed: float = 0.0
    max_speed: float = 0.0
    is_online: bool = True
    last_seen_at: datetime | None = None
    last_lat: float | None = None
    last_lng: float | None = None

    # Joined profile details
    display_name: str = "Rider"
    avatar_url: str | None = None
    vehicle_type: str = "bike"

    @classmethod
    def from_dict(cls, data: dict) -> RideMember:
        profile = data.get("profiles", {}) or {}
        return cls(
            id=data.get("id", ""),
            ride_id=data.get("ride_id", ""),
            user_id=data.get("user_id", ""),
            role=data.get("role", "member"),
            left_at=datetime.fromisoformat(data["left_at"]) if data.get("left_at") else None,
            marker_color=data.get("marker_color", "#2196F3"),
            distance_covered_m=float(data.get("distance_covered_m", 0.0)),
            moving_time_s=float(data.get("moving_time_s", 0.0)),
            stopped_time_s=float(data.get("stopped_time_s", 0.0)),
            avg_speed=float(data.get("avg_speed", 0.0)),
            max_speed=float(data.get("max_speed", 0.0)),
            is_online=bool(data.get("is_online", True)),
            last_lat=data.get("last_lat"),
            last_lng=data.get("last_lng"),
            display_name=profile.get("display_name") or data.get("display_name", "Rider"),
            avatar_url=profile.get("avatar_url") or data.get("avatar_url"),
            vehicle_type=profile.get("vehicle_type") or data.get("vehicle_type", "bike"),
        )


@dataclass
class Ride:
    id: str
    host_id: str
    name: str
    join_code: str
    status: str = "draft"  # draft, active, ended, cancelled
    start_name: str = ""
    start_lat: float = 0.0
    start_lng: float = 0.0
    dest_name: str = ""
    dest_lat: float = 0.0
    dest_lng: float = 0.0
    route_polyline: str = ""
    route_instructions: list[dict] = field(default_factory=list)
    total_distance_m: float = 0.0
    est_duration_s: float = 0.0
    max_members: int = 10
    is_offline_ready: bool = False
    created_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None

    # Joined stops and members
    stops: list[RideStop] = field(default_factory=list)
    members: list[RideMember] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> Ride:
        return cls(
            id=data.get("id", ""),
            host_id=data.get("host_id", ""),
            name=data.get("name", "Group Ride"),
            join_code=data.get("join_code", ""),
            status=data.get("status", "draft"),
            start_name=data.get("start_name", ""),
            start_lat=float(data.get("start_lat", 0.0)),
            start_lng=float(data.get("start_lng", 0.0)),
            dest_name=data.get("dest_name", ""),
            dest_lat=float(data.get("dest_lat", 0.0)),
            dest_lng=float(data.get("dest_lng", 0.0)),
            route_polyline=data.get("route_polyline", ""),
            route_instructions=data.get("route_instructions", []) or [],
            total_distance_m=float(data.get("total_distance_m", 0.0)),
            est_duration_s=float(data.get("est_duration_s", 0.0)),
            max_members=int(data.get("max_members", 10)),
            is_offline_ready=bool(data.get("is_offline_ready", False)),
        )

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "name": self.name,
            "join_code": self.join_code,
            "status": self.status,
            "start_name": self.start_name,
            "start_lat": self.start_lat,
            "start_lng": self.start_lng,
            "dest_name": self.dest_name,
            "dest_lat": self.dest_lat,
            "dest_lng": self.dest_lng,
            "route_polyline": self.route_polyline,
            "route_instructions": self.route_instructions,
            "total_distance_m": int(self.total_distance_m),
            "est_duration_s": int(self.est_duration_s),
            "max_members": self.max_members,
            "is_offline_ready": self.is_offline_ready,
        }
