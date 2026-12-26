"""View lifecycle with a synthetic Flet page and disposable realtime channel."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.ride import Ride
from app.services.auth_service import AuthService
from app.services.ride_service import RideService
from app.services.supabase_client import reset_supabase_client, set_supabase_client
from app.views import live_ride


@pytest.fixture
def scene(monkeypatch):
    page = MagicMock(route="/live?id=r&code=ABCDEF", app_visible=True)
    client, db = MagicMock(), MagicMock()
    channel = client.channel.return_value
    channel.subscribe = AsyncMock()
    channel.send_broadcast = AsyncMock()
    client.remove_channel = AsyncMock()
    set_supabase_client(client)
    monkeypatch.setattr(live_ride, "LocalDb", lambda: db)
    monkeypatch.setattr(live_ride, "go", MagicMock())
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="host"))
    ride = Ride("r", "host", "Test", "ABCDEF", status="active")
    monkeypatch.setattr(RideService, "get_ride_by_code", AsyncMock(return_value=(ride, [], [])))
    monkeypatch.setattr(RideService, "end_ride", AsyncMock())
    monkeypatch.setattr(RideService, "can_share_location", AsyncMock(return_value=False))
    view = live_ride.live_ride_view(page)
    yield SimpleNamespace(page=page, db=db, client=client, channel=channel, view=view,
                          start=page.run_task.call_args.args[0])
    reset_supabase_client()


@pytest.mark.parametrize("button", [-1, -2])
async def test_end_or_leave_once(scene, button):
    await scene.start()
    await scene.view.controls[-2].controls[button].on_click(None)
    scene.view.will_unmount()
    scene.client.remove_channel.assert_awaited_once_with(scene.channel)
    scene.db.close.assert_called_once()
    scene.page.run_task.reset_mock()
    callback = scene.channel.on_broadcast.call_args.kwargs["callback"]
    callback({"event": "ride_ended", "payload": {"ride_id": "r"}})
    scene.page.run_task.assert_not_called()


async def test_unmount_during_subscription(scene):
    started = asyncio.Event()

    async def subscribe():
        started.set()
        await asyncio.Event().wait()

    scene.channel.subscribe.side_effect = subscribe
    task = asyncio.create_task(scene.start())
    await asyncio.wait_for(started.wait(), 1)
    scene.view.will_unmount()
    await asyncio.wait_for(scene.page.run_task.call_args.args[0](), 1)
    assert task.cancelled()
    scene.client.remove_channel.assert_awaited_once_with(scene.channel)
    scene.db.close.assert_called_once()
