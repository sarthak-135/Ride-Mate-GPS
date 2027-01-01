"""Exercise lobby polling with synthetic membership and status transitions."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.ride import Ride, RideMember
from app.views import lobby


@pytest.fixture
def scene(monkeypatch):
    page = MagicMock(route="/lobby?code=ABCDEF&id=r", app_visible=True)
    svc = AsyncMock()
    monkeypatch.setattr(lobby, "REFRESH_SECONDS", 0)
    monkeypatch.setattr(lobby, "go", MagicMock())
    view = lobby.lobby_view(page, svc)
    return page, svc, view, page.run_task.call_args.args[0]


def snapshot(status="draft", rid="r"):
    return Ride(rid, "host", "Trip", "ABCDEF", status=status), [], []


async def test_poll_retries_filters_departures_and_routes_once(scene):
    page, svc, view, watch = scene
    draft = snapshot()
    draft[2].extend([RideMember("one", "r", "host"), RideMember.from_dict({
        "user_id": "old", "left_at": "2027-01-01T12:00:00Z",
    })])
    counts = []
    page.update.side_effect = lambda: counts.append(len(view.controls[3].controls))
    svc.get_ride_by_code.side_effect = [TimeoutError(), draft, snapshot("active")]
    await asyncio.wait_for(watch(), 1)
    assert counts == [0, 1]
    lobby.go.assert_called_once_with(page, "/live?code=ABCDEF&id=r")
    assert svc.get_ride_by_code.await_count == 3
    view.will_unmount()
    page.run_task.return_value.cancel.assert_called_once()


async def test_roster_changes_without_manual_refresh(scene):
    page, svc, view, watch = scene
    first, second = snapshot(), snapshot()
    first[2].append(RideMember("one", "r", "host"))
    second[2].extend([*first[2], RideMember("two", "r", "guest")])
    svc.get_ride_by_code.side_effect = [first, second]
    counts = []

    def observe():
        counts.append(len(view.controls[3].controls))
        if len(counts) == 2:
            page.route = "/home"

    page.update.side_effect = observe
    await asyncio.wait_for(watch(), 1)
    assert counts == [1, 2]
    lobby.go.assert_not_called()


async def test_ignore_wrong_ride_and_late_response(scene):
    page, svc, view, watch = scene

    async def read(code):
        if svc.get_ride_by_code.await_count == 1:
            return snapshot("active", "other")
        view.will_unmount()
        return snapshot("active")

    svc.get_ride_by_code.side_effect = read
    await asyncio.wait_for(watch(), 1)
    assert page.update.call_count == 1
    lobby.go.assert_not_called()
