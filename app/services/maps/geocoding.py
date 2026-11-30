"""Place search and geocoding via Photon (photon.komoot.io)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.models.route import Waypoint

logger = logging.getLogger(__name__)

PHOTON_API_URL = "https://photon.komoot.io/api/"
PHOTON_REVERSE_URL = "https://photon.komoot.io/reverse"

# Photon blocks default httpx/python user-agents with 403 — identify the app
# per the Photon usage policy.
PHOTON_HEADERS = {"User-Agent": "RideMate/0.1 (group-ride companion app)"}


class GeocodingService:
    """Async client for Photon place search and reverse geocoding."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        self._client = httpx.AsyncClient(timeout=10.0, headers=PHOTON_HEADERS)
        return self._client

    async def search(
        self,
        query: str,
        limit: int = 5,
        bias_lat: float | None = None,
        bias_lng: float | None = None,
    ) -> list[Waypoint]:
        """Search for places or addresses by text query."""
        if not query or len(query.strip()) < 2:
            return []

        client = await self._get_client()
        params: dict[str, Any] = {"q": query.strip(), "limit": limit}
        if bias_lat is not None and bias_lng is not None:
            params["lat"] = bias_lat
            params["lon"] = bias_lng

        try:
            resp = await client.get(PHOTON_API_URL, params=params, headers=PHOTON_HEADERS)
            resp.raise_for_status()
            data = resp.json()
            return self._parse_features(data.get("features", []))
        except Exception as e:
            logger.warning("Geocoding search error for '%s': %s", query, e)
            return []

    async def reverse(self, lat: float, lng: float) -> Waypoint:
        """Reverse geocode coordinates into a human-readable place name."""
        client = await self._get_client()
        try:
            resp = await client.get(
                PHOTON_REVERSE_URL, params={"lat": lat, "lon": lng},
                headers=PHOTON_HEADERS,
            )
            resp.raise_for_status()
            data = resp.json()
            features = self._parse_features(data.get("features", []))
            if features:
                return features[0]
        except Exception as e:
            logger.warning("Reverse geocoding error for (%f, %f): %s", lat, lng, e)

        return Waypoint(lat=lat, lng=lng, name=f"{lat:.4f}, {lng:.4f}")

    def _parse_features(self, features: list[dict]) -> list[Waypoint]:
        results: list[Waypoint] = []
        for feat in features:
            geom = feat.get("geometry", {})
            coords = geom.get("coordinates", [])
            if len(coords) < 2:
                continue

            lng, lat = coords[0], coords[1]
            props = feat.get("properties", {})
            name = props.get("name") or props.get("street") or props.get("city") or "Location"

            address_parts = [
                props.get("street"),
                props.get("city") or props.get("town"),
                props.get("state"),
                props.get("country"),
            ]
            address = ", ".join(p for p in address_parts if p)

            results.append(Waypoint(lat=lat, lng=lng, name=name, address=address))

        return results
