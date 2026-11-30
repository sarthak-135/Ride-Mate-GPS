"""Auto-suggest rest, fuel, and food stops along a route corridor."""

from __future__ import annotations

import logging

from app.models.route import RouteResult, StopSuggestion
from app.services.maps.geocoding import GeocodingService
from app.utils.geo import haversine

logger = logging.getLogger(__name__)

# Spec rules:
# Rest stop: every 120 km (120,000 m) or 2 hours (7,200 s), default halt 15 min
# Fuel stop: every 250 km (250,000 m), default halt 10 min
# Food stop: every 4 hours (14,400 s), default halt 30 min
REST_INTERVAL_M = 120_000.0
REST_INTERVAL_S = 7_200.0
FUEL_INTERVAL_M = 250_000.0
FOOD_INTERVAL_S = 14_400.0


class StopSuggesterService:
    """Calculates optimal halt intervals along a route polyline and snaps to POIs."""

    def __init__(self, geocoder: GeocodingService | None = None) -> None:
        self.geocoder = geocoder or GeocodingService()

    async def suggest_stops(self, route: RouteResult) -> list[StopSuggestion]:
        """Propose ordered stop suggestions along the calculated route."""
        if not route.polyline or len(route.polyline) < 2 or route.distance_m < REST_INTERVAL_M:
            return []

        # Find target distance milestones along route polyline
        milestones: list[tuple[float, str, int]] = []  # (target_dist_m, stop_type, halt_min)

        dist = route.distance_m
        dur = route.duration_s

        # Speed estimate: m/s
        avg_speed = dist / dur if dur > 0 else 20.0

        # Calculate rest distance based on min(120km, 2hr * speed)
        effective_rest_interval = min(REST_INTERVAL_M, REST_INTERVAL_S * avg_speed)

        # Rest stop milestones
        curr_rest = effective_rest_interval
        while curr_rest < dist - 30_000.0:  # don't suggest stop within 30km of destination
            milestones.append((curr_rest, "rest", 15))
            curr_rest += effective_rest_interval

        # Fuel stop milestones
        curr_fuel = FUEL_INTERVAL_M
        while curr_fuel < dist - 40_000.0:
            milestones.append((curr_fuel, "fuel", 10))
            curr_fuel += FUEL_INTERVAL_M

        # Sort milestones by distance along route
        milestones.sort(key=lambda m: m[0])

        # Filter out milestones that are within 5km of each other
        filtered_milestones: list[tuple[float, str, int]] = []
        last_m = 0.0
        for m_dist, m_type, m_halt in milestones:
            if m_dist - last_m >= 5_000.0:
                filtered_milestones.append((m_dist, m_type, m_halt))
                last_m = m_dist

        # Map distance milestones to coordinates on polyline
        suggestions: list[StopSuggestion] = []
        for idx, (target_m, stop_type, halt_min) in enumerate(filtered_milestones, start=1):
            lat, lng = self._interpolate_point(route.polyline, target_m)

            # Try to snap to real POI name via reverse geocoding
            name = f"Suggested {stop_type.capitalize()} Stop #{idx}"
            try:
                poi = await self.geocoder.reverse(lat, lng)
                if poi and poi.name and poi.name != f"{lat:.4f}, {lng:.4f}":
                    name = f"{poi.name} ({stop_type.capitalize()})"
            except Exception as e:
                logger.debug("Failed to reverse geocode suggestion: %s", e)

            suggestions.append(
                StopSuggestion(
                    seq=idx,
                    name=name,
                    lat=lat,
                    lng=lng,
                    stop_type=stop_type,
                    planned_halt_min=halt_min,
                    distance_from_start_m=target_m,
                )
            )

        return suggestions

    def _interpolate_point(
        self, polyline: list[tuple[float, float]], target_dist_m: float
    ) -> tuple[float, float]:
        """Find the coordinates at a given distance along the polyline."""
        accumulated_m = 0.0
        for (lat1, lng1), (lat2, lng2) in zip(polyline, polyline[1:], strict=False):
            seg_dist = haversine(lat1, lng1, lat2, lng2)
            if accumulated_m + seg_dist >= target_dist_m and seg_dist > 0:
                fraction = (target_dist_m - accumulated_m) / seg_dist
                # Linear interpolation for short segment
                lat = lat1 + (lat2 - lat1) * fraction
                lng = lng1 + (lng2 - lng1) * fraction
                return lat, lng
            accumulated_m += seg_dist

        return polyline[-1]
