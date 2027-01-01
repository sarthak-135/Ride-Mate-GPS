"""Isolated Flet sensor checks, with no real coordinates or device access."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from flet_geolocator import GeolocatorPosition

from app.services.native_gps import Permission, device_ping, sample


def sensor():
    geo = MagicMock()
    geo.get_permission_status = AsyncMock(return_value=Permission.WHILE_IN_USE)
    geo.is_location_service_enabled = AsyncMock(return_value=True)
    geo.get_current_position = AsyncMock(return_value=GeolocatorPosition(
        latitude=1, longitude=2, timestamp=datetime.now(UTC), speed=3, accuracy=8.5,
    ))
    return geo


@pytest.mark.parametrize("field,value", [
    ("latitude", float("nan")), ("longitude", 190), ("accuracy", -3),
    ("accuracy", 0), ("timestamp", datetime.now(UTC) - timedelta(minutes=5)),
    ("timestamp", None),
])
def test_invalid_measurements(field, value):
    pos = sensor().get_current_position.return_value
    setattr(pos, field, value)
    with pytest.raises(ValueError):
        device_ping(pos)


async def test_permission_denied():
    geo = sensor()
    geo.get_permission_status.return_value = Permission.DENIED
    geo.request_permission = AsyncMock(return_value=Permission.DENIED_FOREVER)
    msg = await sample(geo, lambda: True, AsyncMock(return_value=True), AsyncMock(), print)
    assert "denied" in msg
    geo.get_current_position.assert_not_awaited()


async def test_revoked_during_read():
    geo, deliver = sensor(), AsyncMock()
    geo.get_permission_status.side_effect = [Permission.ALWAYS] * 2 + [Permission.DENIED]
    msg = await sample(geo, lambda: True, AsyncMock(return_value=True), deliver, print)
    assert "revoked" in msg
    deliver.assert_not_awaited()


async def test_multiple_fixes_and_hide(monkeypatch):
    geo = sensor()
    deliver = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    await sample(geo, lambda: deliver.await_count < 2, AsyncMock(return_value=True), deliver, print)
    assert deliver.await_count == 2
    ping = deliver.await_args.args[0]
    assert ping.ts == geo.get_current_position.return_value.timestamp
    assert (ping.lat, ping.lng, ping.speed, ping.accuracy) == (1, 2, 3, 8.5)


async def test_hidden_during_read():
    geo, deliver = sensor(), AsyncMock()
    await sample(geo, lambda: not geo.get_current_position.called,
                 AsyncMock(return_value=True), deliver, print)
    geo.get_current_position.assert_awaited_once()
    deliver.assert_not_awaited()


async def test_reconnect_rechecks_access_before_replay(monkeypatch):
    geo, deliver, replay = sensor(), AsyncMock(), AsyncMock()
    access = AsyncMock(side_effect=[True, False, True])
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    await sample(geo, lambda: not deliver.called, access, deliver, print, replay)
    replay.assert_awaited_once()
    geo.get_current_position.assert_awaited_once()
    assert access.await_count == 3
