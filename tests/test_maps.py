"""Tests for MapProvider, GeocodingService, RoutingService, and StopSuggesterService."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.route import RouteResult, RouteStep
from app.services.maps.geocoding import GeocodingService
from app.services.maps.osm_provider import OSMProvider
from app.services.maps.routing import RoutingService
from app.services.maps.stop_suggester import StopSuggesterService


class TestMapProvider:
    def test_osm_provider_returns_tile_and_attribution(self):
        provider = OSMProvider()
        assert "{z}" in provider.get_tile_url_template()
        assert "OpenStreetMap" in provider.get_attribution()


class TestGeocodingService:
    @pytest.mark.asyncio
    async def test_search_parses_features(self):
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "features": [
                {
                    "geometry": {"coordinates": [77.5946, 12.9716]},
                    "properties": {
                        "name": "Cubbon Park",
                        "city": "Bengaluru",
                        "state": "Karnataka",
                        "country": "India",
                    },
                }
            ]
        }
        mock_client.get.return_value = mock_resp

        service = GeocodingService(client=mock_client)
        results = await service.search("Cubbon")

        assert len(results) == 1
        assert results[0].name == "Cubbon Park"
        assert results[0].lat == 12.9716
        assert results[0].lng == 77.5946
        assert "Bengaluru" in results[0].address


class TestRoutingService:
    @pytest.mark.asyncio
    async def test_osrm_routing_success(self):
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "routes": [
                {
                    "distance": 15000.0,
                    "duration": 1800.0,
                    "geometry": {
                        "coordinates": [[77.5, 12.9], [77.6, 13.0]]
                    },
                    "legs": [
                        {
                            "steps": [
                                {
                                    "distance": 15000.0,
                                    "duration": 1800.0,
                                    "maneuver": {"instruction": "Drive north"},
                                }
                            ]
                        }
                    ],
                }
            ]
        }
        mock_client.get.return_value = mock_resp

        service = RoutingService(client=mock_client)
        result = await service.calculate_route([(12.9, 77.5), (13.0, 77.6)])

        assert result.distance_m == 15000.0
        assert result.duration_s == 1800.0
        assert len(result.polyline) == 2
        assert result.polyline[0] == (12.9, 77.5)
        assert len(result.steps) == 1
        assert result.steps[0].instruction == "Drive north"


class TestStopSuggesterService:
    @pytest.mark.asyncio
    async def test_short_route_suggests_no_stops(self):
        suggester = StopSuggesterService()
        short_route = RouteResult(
            polyline=[(12.9, 77.5), (12.95, 77.55)],
            distance_m=10_000.0,
            duration_s=600.0,
        )
        stops = await suggester.suggest_stops(short_route)
        assert len(stops) == 0

    @pytest.mark.asyncio
    async def test_long_route_suggests_rest_and_fuel_stops(self):
        # 300 km route: should trigger rest stops (120km, 240km) and fuel stop (250km)
        # Polyline with points roughly every 50km along a straight meridian
        polyline = [(0.0 + i * 0.45, 0.0) for i in range(8)]
        long_route = RouteResult(
            polyline=polyline,
            distance_m=350_000.0,
            duration_s=18_000.0,
            steps=[RouteStep(instruction="Straight", distance_m=350000.0, duration_s=18000.0)],
        )

        mock_geocoder = MagicMock()
        mock_geocoder.reverse = AsyncMock(return_value=None)
        suggester = StopSuggesterService(geocoder=mock_geocoder)

        stops = await suggester.suggest_stops(long_route)
        assert len(stops) >= 2
        types = [s.stop_type for s in stops]
        assert "rest" in types
        assert "fuel" in types
