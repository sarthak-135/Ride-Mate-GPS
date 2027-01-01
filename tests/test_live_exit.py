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
    monkeypatch.setattr(RideService, "end_ride", AsyncMock(return_value=True))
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


async def test_member_rechecks_end_and_navigates_once(scene, monkeypatch):
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="member"))
    status = AsyncMock(side_effect=["active", TimeoutError(), "ended"])
    monkeypatch.setattr(RideService, "ride_status", status)
    await scene.start()
    callback = scene.channel.on_broadcast.call_args.kwargs["callback"]
    callback({"event": "ride_ended", "payload": {"ride_id": "r"}})
    check = scene.page.run_task.call_args.args[0]
    await check()
    await check()
    live_ride.go.assert_not_called()
    scene.db.close.assert_not_called()
    await asyncio.gather(check(), check())
    live_ride.go.assert_called_once_with(scene.page, "/summary?code=ABCDEF&id=r")
    scene.db.close.assert_called_once()
    scene.client.remove_channel.assert_awaited_once()
    status.assert_awaited_with("r")


async def test_missed_end_event(scene, monkeypatch):
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value="member"))
    monkeypatch.setattr(RideService, "ride_status", AsyncMock(return_value="ended"))
    await scene.start()
    watch = scene.page.run_task.call_args.args[0]
    await asyncio.wait_for(watch(), 1)
    live_ride.go.assert_called_once_with(scene.page, "/summary?code=ABCDEF&id=r")


async def test_summary_renders_ended_ride_and_rejects_active(scene):
    from app.services.ride_service import RideNotFoundError
    from app.views.misc import summary_view

    query = MagicMock()
    scene.client.table.return_value = query
    query.select.return_value = query.eq.return_value = query.limit.return_value = query
    query.order.return_value = query
    ended = SimpleNamespace(data=[dict(id="r", status="ended", name="Completed trip")])
    empty = SimpleNamespace(data=[])
    query.execute = AsyncMock(side_effect=[
        ended, empty, empty, SimpleNamespace(data=[dict(id="r", status="active")]),
    ])
    scene.page.route = "/summary?code=ABCDEF&id=r"
    summary = summary_view(scene.page)
    await scene.page.run_task.call_args.args[0]()
    assert summary.controls[1].controls[0].value == "Completed trip"
    query.eq.assert_any_call("id", "r")
    with pytest.raises(RideNotFoundError):
        await RideService().ended_summary("r")


@pytest.mark.parametrize("uid,expected", [("host", 1), ("member", 0), (None, 0)])
async def test_end_control_only_after_host_lookup(scene, monkeypatch, uid, expected):
    monkeypatch.setattr(AuthService, "get_current_user_id", AsyncMock(return_value=uid))
    actions = scene.view.controls[-2]

    def labels():
        return [button.content.value for button in actions.controls]

    assert live_ride.S.LIVE_RIDE_END not in labels()
    await scene.start()
    assert labels().count(live_ride.S.LIVE_RIDE_END) == expected
    assert live_ride.S.LIVE_RIDE_LEAVE in labels()


async def test_no_end_control_if_lookup_fails(scene, monkeypatch):
    monkeypatch.setattr(RideService, "get_ride_by_code", AsyncMock(side_effect=TimeoutError()))
    await scene.start()
    labels = [button.content.value for button in scene.view.controls[-2].controls]
    assert live_ride.S.LIVE_RIDE_END not in labels


@pytest.mark.parametrize("result", [None, False, TimeoutError()])
async def test_unconfirmed_end_never_broadcasts_or_leaves(scene, result):
    await scene.start()
    RideService.end_ride.side_effect = [result]
    await scene.view.controls[-2].controls[-1].on_click(None)
    scene.channel.send_broadcast.assert_not_awaited()
    scene.client.remove_channel.assert_not_awaited()
    live_ride.go.assert_not_called()


async def test_account_change_prevents_host_action(scene):
    await scene.start()
    AuthService.get_current_user_id.return_value = "member"
    await scene.view.controls[-2].controls[-1].on_click(None)
    RideService.end_ride.assert_not_awaited()
    scene.channel.send_broadcast.assert_not_awaited()


async def test_repeated_end_click_only_broadcasts_once(scene):
    await scene.start()
    end = scene.view.controls[-2].controls[-1].on_click
    await asyncio.gather(end(None), end(None))
    RideService.end_ride.assert_awaited_once_with("r", "host")
    scene.channel.send_broadcast.assert_awaited_once_with("ride_ended", {"ride_id": "r"})


async def test_quick_message_envelope_and_deduplication(scene, monkeypatch):
    key = "11111111-1111-4111-8111-111111111111"
    monkeypatch.setattr(live_ride, "post_alert", AsyncMock(return_value=key))
    monkeypatch.setattr(live_ride, "read_alert", AsyncMock(return_value="wait_up"))
    await scene.start()
    controls = scene.view.controls[-2].controls
    await next(c for c in controls if c.content.value == "Wait for me").on_click(None)
    payload = {"ride_id": "r", "alert_id": key}
    scene.channel.send_broadcast.assert_awaited_once_with("alert", payload)
    callback = scene.channel.on_broadcast.call_args.kwargs["callback"]
    scene.page.run_task.reset_mock()
    for invalid in [None, [], {"event": "alert", "payload": 1},
                    {"event": "position", "payload": {"event": "alert"}}]:
        callback(invalid)
    scene.page.run_task.assert_not_called()
    callback({"event": "alert", "payload": dict(payload, message="fake SOS")})
    receive, data = scene.page.run_task.call_args.args
    await receive(dict(data, ride_id="other"))
    await receive(data)
    await receive(data)
    live_ride.read_alert.assert_awaited_once_with("r", "host", key)
    assert scene.view.controls[-4].controls[0].content.value == "Wait for me!"


async def test_alert_requires_fresh_authenticated_record(scene, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.services.quick_messages import read_alert

    query = scene.client.table.return_value
    query.select.return_value = query.eq.return_value = query.limit.return_value = query
    now = datetime.now(UTC)
    row = dict(user_id="member", type="fuel", ride_id="r", created_at=now.isoformat())
    query.execute = AsyncMock(return_value=SimpleNamespace(data=[row]))
    assert await read_alert("r", "host", "id") is None
    monkeypatch.setattr(RideService, "can_share_location", AsyncMock(return_value=True))
    assert await read_alert("r", "host", "id") == "fuel"
    assert await read_alert("other", "host", "id") is None
    row["created_at"] = (now - timedelta(minutes=3)).isoformat()
    assert await read_alert("r", "host", "id") is None
