"""Exercise Live Ride with synthetic positions and no network or device access."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.ride import Ride
from app.services.auth_service import AuthService
from app.services.ride_service import RideService
from app.services.supabase_client import reset_supabase_client, set_supabase_client
from app.views import live_ride


@pytest.mark.parametrize("row,expected", [
    (None, False),
    ({"left_at": None, "rides": {"status": "active"}}, True),
    ({"left_at": "left", "rides": {"status": "active"}}, False),
    ({"left_at": None, "rides": {"status": "ended"}}, False),
    ({"left_at": None, "rides": {"status": "cancelled"}}, False),
])
async def test_current_member_only(row, expected):
    client = MagicMock()
    query = client.table.return_value
    query.select.return_value = query.eq.return_value = query.limit.return_value = query
    query.execute = AsyncMock(return_value=SimpleNamespace(data=[row] if row else []))
    set_supabase_client(client)
    try:
        assert await RideService().can_share_location("ride", "member") is expected
        query.eq.assert_any_call("ride_id", "ride")
        query.eq.assert_any_call("user_id", "member")
    finally:
        reset_supabase_client()


@pytest.mark.parametrize("checks, sends, queues", [
    ([False], 0, 0),
    ([TimeoutError()], 0, 0),
    ([True, False], 0, 0),
    ([True, True, False], 1, 0),
    ([True, True, True], 1, 1),
])
async def test_sharing_boundaries(monkeypatch, checks, sends, queues):
    page = MagicMock(route="/live?id=r&code=ABCDEF")
    rt, db = MagicMock(), MagicMock()
    rt.leave = AsyncMock()
    rt.join = AsyncMock()
    rt.broadcast = AsyncMock(return_value=False)
    monkeypatch.setattr(live_ride, "RealtimeService", lambda: rt)
    monkeypatch.setattr(live_ride, "LocalDb", lambda: db)
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="member"))
    ride = Ride("r", "host", "Test", "ABCDEF", status="active")
    monkeypatch.setattr(RideService, "get_ride_by_code", AsyncMock(return_value=(ride, [], [])))
    monkeypatch.setattr(RideService, "ride_status", AsyncMock(return_value="active"))
    gate = AsyncMock(side_effect=checks)
    monkeypatch.setattr(RideService, "can_share_location", gate)
    geo = MagicMock()
    geo.get_permission_status = AsyncMock(return_value=live_ride.ALLOWED[0])
    monkeypatch.setattr(live_ride, "Geolocator", lambda: geo)

    async def one_fix(sensor, visible, allowed, deliver, show, replay):
        await deliver(live_ride.Ping(1, 2, live_ride.datetime.now(live_ride.UTC), accuracy=7))
        return "Done"

    monkeypatch.setattr(live_ride, "sample", one_fix)
    view = live_ride.live_ride_view(page)
    await page.run_task.call_args.args[0]()
    rt.join.assert_awaited_once_with("r")
    actions = view.controls[-2]
    import asyncio

    await asyncio.create_task(actions.controls[0].on_click(None))
    assert gate.await_count == len(checks)
    assert rt.broadcast.await_count == sends
    assert db.queue_ping.call_count == queues


async def test_sensor_to_transport_and_unmount(monkeypatch):
    import asyncio

    import flet_map as fmap
    from flet_geolocator import GeolocatorPosition

    from app.models.ride import RideMember

    page = MagicMock(route="/live?id=r&code=ABCDEF", app_visible=True)
    geo, rt = MagicMock(), MagicMock()
    geo.get_permission_status = AsyncMock(return_value=live_ride.ALLOWED[0])
    geo.is_location_service_enabled = AsyncMock(return_value=True)
    timestamp = live_ride.datetime.now(live_ride.UTC)
    geo.get_current_position = AsyncMock(return_value=GeolocatorPosition(
        latitude=1, longitude=2, speed=2, accuracy=11, timestamp=timestamp,
    ))
    monkeypatch.setattr(live_ride, "Geolocator", lambda: geo)
    monkeypatch.setattr(live_ride, "RealtimeService", lambda: rt)
    monkeypatch.setattr(live_ride, "LocalDb", MagicMock())
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="member"))
    ride = Ride("r", "host", "Test", "ABCDEF", status="active")
    members = [RideMember("m", "r", "member")]
    lookup = AsyncMock(return_value=(ride, [], members))
    monkeypatch.setattr(RideService, "get_ride_by_code", lookup)
    monkeypatch.setattr(RideService, "can_share_location", AsyncMock(return_value=True))
    rt.leave = AsyncMock()
    rt.join = AsyncMock()
    sent = asyncio.Event()

    async def send(event, payload):
        sent.set()
        return True

    rt.broadcast = AsyncMock(side_effect=send)
    view = live_ride.live_ride_view(page)
    await page.run_task.call_args.args[0]()
    geo.get_current_position.assert_not_called()
    task = asyncio.create_task(view.controls[-2].controls[0].on_click(None))
    await asyncio.wait_for(sent.wait(), 2)
    layers = view.controls[4].content.layers
    markers = [m for layer in layers if isinstance(layer, fmap.MarkerLayer) for m in layer.markers]
    assert len(markers) == 1
    point = markers[0].coordinates
    assert (point.latitude, point.longitude) == (1, 2)
    assert members[0].last_seen_at == timestamp
    view.will_unmount()
    await page.run_task.call_args.args[0]()
    rt.leave.assert_awaited_once()
    await asyncio.wait_for(task, 1)
    event, payload = rt.broadcast.await_args.args
    assert event == "position" and payload["ts"] == timestamp.isoformat()
    assert payload["accuracy"] == 11 and payload["user_id"] == "member"
    geo.get_current_position.assert_awaited_once()
