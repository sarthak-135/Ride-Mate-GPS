"""Tests for RideService business rules and constraints."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.ride import MARKER_COLOR_PALETTE, Ride, RideMember, RideStop
from app.models.route import RouteResult, Waypoint
from app.services.ride_service import (
    ActiveRideExistsError,
    RideEndedError,
    RideFullError,
    RideNotFoundError,
    RideService,
)
from app.services.supabase_client import reset_supabase_client, set_supabase_client


class TestRideService:
    @pytest.fixture(autouse=True)
    def clean_client(self):
        reset_supabase_client()
        yield
        reset_supabase_client()

    @pytest.mark.asyncio
    async def test_create_ride_blocks_if_active_ride_exists(self):
        mock_client = MagicMock()
        mock_table = MagicMock()
        # Mock active check returning 1 existing active ride
        mock_query = MagicMock()
        mock_query.eq.return_value = mock_query
        mock_query.in_.return_value = mock_query
        mock_query.execute = AsyncMock(return_value=MagicMock(data=[{"id": "existing-ride-1"}]))
        mock_table.select.return_value = mock_query
        mock_client.table.return_value = mock_table
        set_supabase_client(mock_client)

        service = RideService()
        with pytest.raises(ActiveRideExistsError):
            await service.create_ride(
                host_id="host-1",
                name="Weekend Tour",
                start=Waypoint(12.9, 77.5, "Start"),
                destination=Waypoint(13.0, 77.6, "End"),
                route=RouteResult(distance_m=10000, duration_s=600),
            )

    @pytest.mark.asyncio
    async def test_join_ride_rejects_11th_member(self):
        service = RideService()
        # Mock get_ride_by_code returning 10 members
        mock_ride = Ride(id="r1", host_id="host-1", name="Trip", join_code="ABCDEF", status="draft")
        mock_stops: list[RideStop] = []
        mock_members = [
            RideMember(id=f"m{i}", ride_id="r1", user_id=f"u{i}",
                       marker_color=MARKER_COLOR_PALETTE[i])
            for i in range(10)
        ]

        service.get_ride_by_code = AsyncMock(return_value=(mock_ride, mock_stops, mock_members))

        with pytest.raises(RideFullError):
            await service.join_ride("ABCDEF", user_id="u11")

    @pytest.mark.asyncio
    async def test_join_ride_assigns_distinct_marker_color(self):
        service = RideService()
        mock_ride = Ride(id="r1", host_id="host-1", name="Trip", join_code="ABCDEF", status="draft")
        mock_stops: list[RideStop] = []
        # Currently 2 members joined
        mock_members = [
            RideMember(id="m0", ride_id="r1", user_id="u0", marker_color=MARKER_COLOR_PALETTE[0]),
            RideMember(id="m1", ride_id="r1", user_id="u1", marker_color=MARKER_COLOR_PALETTE[1]),
        ]
        service.get_ride_by_code = AsyncMock(return_value=(mock_ride, mock_stops, mock_members))

        mock_client = MagicMock()
        mock_table = MagicMock()
        mock_insert = MagicMock()
        # Expected next color is MARKER_COLOR_PALETTE[2]
        expected_color = MARKER_COLOR_PALETTE[2]
        mock_insert.execute = AsyncMock(
            return_value=MagicMock(
                data=[{"id": "m2", "ride_id": "r1", "user_id": "u2",
                       "marker_color": expected_color}]
            )
        )
        mock_table.insert.return_value = mock_insert
        mock_client.table.return_value = mock_table
        set_supabase_client(mock_client)

        member = await service.join_ride("ABCDEF", user_id="u2")
        assert member.marker_color == expected_color

    @pytest.mark.asyncio
    async def test_get_ride_by_code_raises_not_found(self):
        mock_client = MagicMock()
        mock_table = MagicMock()
        mock_query = MagicMock()
        mock_query.eq.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.execute = AsyncMock(return_value=MagicMock(data=[]))
        mock_table.select.return_value = mock_query
        mock_client.table.return_value = mock_table
        set_supabase_client(mock_client)

        service = RideService()
        with pytest.raises(RideNotFoundError):
            await service.get_ride_by_code("UNKNOWN")

    @pytest.mark.asyncio
    async def test_get_ride_by_code_raises_if_ended(self):
        mock_client = MagicMock()
        mock_table = MagicMock()
        mock_query = MagicMock()
        mock_query.eq.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.execute = AsyncMock(
            return_value=MagicMock(data=[{"id": "r1", "status": "ended", "join_code": "OLDCOD"}])
        )
        mock_table.select.return_value = mock_query
        mock_client.table.return_value = mock_table
        set_supabase_client(mock_client)

        service = RideService()
        with pytest.raises(RideEndedError):
            await service.get_ride_by_code("OLDCOD")
