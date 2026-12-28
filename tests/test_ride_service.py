"""Tests for RideService business rules and constraints."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.ride import MARKER_COLOR_PALETTE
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
        client = MagicMock()
        client.rpc.return_value.execute = AsyncMock(return_value=MagicMock(data={"error": "full"}))
        set_supabase_client(client)
        with pytest.raises(RideFullError):
            await service.join_ride("ABCDEF", user_id="u11")

    @pytest.mark.asyncio
    async def test_join_ride_assigns_distinct_marker_color(self):
        client = MagicMock()
        row = {"id": "m2", "ride_id": "r1", "user_id": "u2",
               "marker_color": MARKER_COLOR_PALETTE[2]}
        client.rpc.return_value.execute = AsyncMock(return_value=MagicMock(data=row))
        set_supabase_client(client)
        member = await RideService().join_ride(" abcdef ", user_id="u2")
        assert member.marker_color == MARKER_COLOR_PALETTE[2]
        client.rpc.assert_called_once_with("join_invite", {"p_code": "ABCDEF"})
        client.table.assert_not_called()

    @pytest.mark.asyncio
    async def test_join_expired_invite_does_not_fall_back_to_insert(self):
        client = MagicMock()
        response = MagicMock(data={"error": "invalid"})
        client.rpc.return_value.execute = AsyncMock(return_value=response)
        set_supabase_client(client)
        with pytest.raises(RideNotFoundError):
            await RideService().join_ride("ABCDEF", "u1")
        client.table.assert_not_called()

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

    @pytest.mark.asyncio
    async def test_atomic_creation_retries_collision_and_preserves_stops(self):
        from app.models.ride import RideStop

        client = MagicMock()
        client.table.return_value.select.return_value.eq.return_value.in_.return_value.execute = (
            AsyncMock(return_value=MagicMock(data=[]))
        )
        client.rpc.return_value.execute = AsyncMock(side_effect=[
            MagicMock(data={"error": "code_taken"}),
            MagicMock(data={"id": "trip", "host_id": "host"}),
        ])
        set_supabase_client(client)
        ride = await RideService().create_ride(
            "host", "Trip", Waypoint(0, 0, "A"), Waypoint(1, 1, "B"),
            RouteResult(distance_m=10, duration_s=2),
            [RideStop("", "", 1, "Rest", 0.5, 0.5)],
        )
        assert ride.id == "trip"
        assert client.rpc.call_count == 2
        method, args = client.rpc.call_args.args
        assert method == "create_ride_with_stops"
        assert args["p_stops"][0]["name"] == "Rest"
        client.table.return_value.insert.assert_not_called()


@pytest.mark.parametrize("data", [
    [], None, [{}], [{"id": "r", "host_id": "host", "status": "active"}],
    [{"id": "other", "host_id": "host", "status": "ended"}],
    [{"id": "r", "host_id": "member", "status": "ended"}],
    [{"id": "r", "host_id": "host", "status": "ended"}] * 2,
])
async def test_end_requires_one_matching_transition(data):
    from app.services.ride_service import RideError

    client = MagicMock()
    query = client.table.return_value
    query.update.return_value = query.eq.return_value = query.in_.return_value = query
    query.execute = AsyncMock(return_value=MagicMock(data=data))
    set_supabase_client(client)
    try:
        with pytest.raises(RideError):
            await RideService().end_ride("r", "host")
        query.eq.assert_any_call("id", "r")
        query.eq.assert_any_call("host_id", "host")
        query.in_.assert_called_once_with("status", ["draft", "active"])
        query.execute.return_value.data = [{"id": "r", "host_id": "host", "status": "ended"}]
        assert await RideService().end_ride("r", "host") is True
    finally:
        reset_supabase_client()
