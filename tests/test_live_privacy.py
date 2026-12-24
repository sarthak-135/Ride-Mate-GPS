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
    rt.join = AsyncMock()
    rt.broadcast = AsyncMock(return_value=False)
    monkeypatch.setattr(live_ride, "RealtimeService", lambda: rt)
    monkeypatch.setattr(live_ride, "LocalDb", lambda: db)
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="member"))
    ride = Ride("r", "host", "Test", "ABCDEF", status="active")
    monkeypatch.setattr(RideService, "get_ride_by_code", AsyncMock(return_value=(ride, [], [])))
    gate = AsyncMock(side_effect=checks)
    monkeypatch.setattr(RideService, "can_share_location", gate)
    view = live_ride.live_ride_view(page)
    await page.run_task.call_args.args[0]()
    rt.join.assert_awaited_once_with("r")
    actions = view.controls[-2]
    await actions.controls[0].on_click(None)
    assert gate.await_count == len(checks)
    assert rt.broadcast.await_count == sends
    assert db.queue_ping.call_count == queues
