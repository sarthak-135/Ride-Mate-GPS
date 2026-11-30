"""Route, waypoint, and stop suggestion models."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Waypoint:
    lat: float
    lng: float
    name: str = ""
    address: str = ""


@dataclass
class RouteStep:
    instruction: str
    distance_m: float
    duration_s: float


@dataclass
class RouteResult:
    polyline: list[tuple[float, float]] = field(default_factory=list)
    distance_m: float = 0.0
    duration_s: float = 0.0
    steps: list[RouteStep] = field(default_factory=list)


@dataclass
class StopSuggestion:
    seq: int
    name: str
    lat: float
    lng: float
    stop_type: str  # rest, fuel, food, custom
    planned_halt_min: int = 15
    distance_from_start_m: float = 0.0
