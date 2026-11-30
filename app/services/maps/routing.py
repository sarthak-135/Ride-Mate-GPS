"""Routing service via OpenRouteService with OSRM fallback."""

from __future__ import annotations

import logging

import httpx

from app.config import settings
from app.models.route import RouteResult, RouteStep

logger = logging.getLogger(__name__)

OSRM_BASE_URL = "https://router.project-osrm.org/route/v1"
ORS_BASE_URL_TMPL = "https://api.openrouteservice.org/v2/directions/{profile}/geojson"

# Travel modes. Motorcycles route on car roads (no free router has a moto
# profile, and without traffic data car/bike free-flow ETAs are identical —
# shown honestly as such). Cycles get genuinely different roads and times.
TRAVEL_MODES = ("car", "bike", "cycle")
ORS_PROFILES = {"car": "driving-car", "bike": "driving-car", "cycle": "cycling-regular"}
OSRM_PROFILES = {"car": "driving", "bike": "driving", "cycle": "cycling"}


class RoutingError(Exception):
    """Raised when route calculation fails."""


class RoutingService:
    """Async routing service supporting ORS with OSRM fallback."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        self._client = httpx.AsyncClient(timeout=15.0)
        return self._client

    async def calculate_route(
        self,
        coordinates: list[tuple[float, float]],
        avoid: list[str] | None = None,
        mode: str = "car",
    ) -> RouteResult:
        """Calculate route through ordered coordinates [(lat, lng), ...].

        `mode` is car|bike|cycle (ORS profile / OSRM profile mapping).
        `avoid` (e.g. ["tollways", "highways", "ferries"]) is honored by
        OpenRouteService; the OSRM fallback ignores it.
        """
        if mode not in TRAVEL_MODES:
            mode = "car"
        if len(coordinates) < 2:
            raise RoutingError("At least 2 points are required for route calculation")

        # Try ORS if API key is configured
        if settings.ors_api_key:
            try:
                return await self._route_ors(coordinates, avoid=avoid, mode=mode)
            except Exception as e:
                logger.warning("ORS routing failed (%s), falling back to OSRM", e)

        # Fallback to OSRM
        return await self._route_osrm(coordinates, mode=mode)

    async def _route_ors(
        self,
        coordinates: list[tuple[float, float]],
        avoid: list[str] | None = None,
        mode: str = "car",
    ) -> RouteResult:
        client = await self._get_client()
        # ORS expects coordinates as [[lng, lat], ...]
        coords = [[lng, lat] for lat, lng in coordinates]
        headers = {
            "Authorization": settings.ors_api_key,
            "Content-Type": "application/json",
        }
        url = ORS_BASE_URL_TMPL.format(profile=ORS_PROFILES.get(mode, "driving-car"))
        body: dict = {"coordinates": coords}
        if avoid:
            body["options"] = {"avoid_features": avoid}

        resp = await client.post(url, json=body, headers=headers)
        resp.raise_for_status()
        data = resp.json()

        features = data.get("features", [])
        if not features:
            raise RoutingError("No route returned by ORS")

        feat = features[0]
        geometry = feat.get("geometry", {})
        # GeoJSON is [lng, lat]
        raw_polyline = geometry.get("coordinates", [])
        polyline = [(pt[1], pt[0]) for pt in raw_polyline]

        props = feat.get("properties", {})
        summary = props.get("summary", {})
        distance_m = float(summary.get("distance", 0.0))
        duration_s = float(summary.get("duration", 0.0))

        steps: list[RouteStep] = []
        segments = props.get("segments", [])
        for seg in segments:
            for st in seg.get("steps", []):
                steps.append(
                    RouteStep(
                        instruction=st.get("instruction", "Continue"),
                        distance_m=float(st.get("distance", 0.0)),
                        duration_s=float(st.get("duration", 0.0)),
                    )
                )

        return RouteResult(
            polyline=polyline,
            distance_m=distance_m,
            duration_s=duration_s,
            steps=steps,
        )

    async def _route_osrm(
        self, coordinates: list[tuple[float, float]], mode: str = "car"
    ) -> RouteResult:
        client = await self._get_client()
        profile = OSRM_PROFILES.get(mode, "driving")
        # OSRM path: /{profile}/lng1,lat1;lng2,lat2;...
        coords_str = ";".join(f"{lng},{lat}" for lat, lng in coordinates)
        url = f"{OSRM_BASE_URL}/{profile}/{coords_str}"
        params = {"overview": "full", "geometries": "geojson", "steps": "true"}

        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        except Exception:
            if profile != "driving":
                # Demo server may only serve driving — retry as driving.
                coords_retry = ";".join(f"{lng},{lat}" for lat, lng in coordinates)
                resp = await client.get(
                    f"{OSRM_BASE_URL}/driving/{coords_retry}", params=params
                )
                resp.raise_for_status()
            else:
                raise
        data = resp.json()

        routes = data.get("routes", [])
        if not routes:
            raise RoutingError("No route found between points")

        route = routes[0]
        geometry = route.get("geometry", {})
        raw_coords = geometry.get("coordinates", [])
        polyline = [(pt[1], pt[0]) for pt in raw_coords]

        distance_m = float(route.get("distance", 0.0))
        duration_s = float(route.get("duration", 0.0))

        steps: list[RouteStep] = []
        for leg in route.get("legs", []):
            for st in leg.get("steps", []):
                instruction = st.get("maneuver", {}).get("instruction")
                if not instruction:
                    modifier = st.get("maneuver", {}).get("modifier", "")
                    typ = st.get("maneuver", {}).get("type", "turn")
                    name = st.get("name", "")
                    instruction = f"{typ.capitalize()} {modifier} onto {name}".strip()

                steps.append(
                    RouteStep(
                        instruction=instruction,
                        distance_m=float(st.get("distance", 0.0)),
                        duration_s=float(st.get("duration", 0.0)),
                    )
                )

        return RouteResult(
            polyline=polyline,
            distance_m=distance_m,
            duration_s=duration_s,
            steps=steps,
        )
