"""Explicitly started, foreground-only GPS sampling for a live ride."""

import asyncio
from datetime import UTC, datetime
from math import isfinite

from flet_geolocator import GeolocatorPermissionStatus as Permission

from app.services.location_service import Ping, sampling_interval_s

ALLOWED = (Permission.WHILE_IN_USE, Permission.ALWAYS)


def device_ping(position) -> Ping:
    """Preserve sensor time and precision. Never substitute clock time or fake accuracy."""
    ts = position.timestamp
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    if not isinstance(ts, datetime) or ts.utcoffset() is None:
        raise ValueError("Missing GPS time zone")
    ts = ts.astimezone(UTC)
    if not -5 <= (datetime.now(UTC) - ts).total_seconds() <= 60:
        raise ValueError("Stale GPS fix")
    lat, lng = float(position.latitude), float(position.longitude)
    speed = float(position.speed or 0)
    accuracy = float(position.accuracy)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180 and isfinite(speed)
            and isfinite(accuracy) and accuracy > 0):
        raise ValueError("Invalid GPS measurement")
    return Ping(lat, lng, ts, speed=max(0, speed), accuracy=accuracy)


async def sample(geo, visible, allowed, deliver, show, replay=None):
    """One running loop per user opt-in. Recheck access after each native read."""
    if not visible() or not await allowed():
        return "Sharing off. Check active membership and connection."
    status = await geo.get_permission_status()
    if status == Permission.DENIED and visible():
        status = await geo.request_permission()
    if status not in ALLOWED:
        return "Location denied. Check app permissions in Settings before retrying."
    while visible():
        if not await allowed():
            if not visible():
                break
            if await geo.get_permission_status() not in ALLOWED:
                return "Location permission revoked. Sharing stopped."
            show("GPS paused. Waiting for active membership and connection.")
            await asyncio.sleep(5)
            continue
        if not await geo.is_location_service_enabled():
            return "Location is disabled. Enable it in Settings to retry."
        if await geo.get_permission_status() not in ALLOWED:
            return "Location permission revoked. Sharing stopped."
        if not visible():
            break
        if replay is not None:
            await replay()
            if await geo.get_permission_status() not in ALLOWED:
                return "Location permission revoked. Sharing stopped."
            if not visible():
                break
        show("GPS on. Waiting for a usable fix.")
        position = await asyncio.wait_for(geo.get_current_position(), timeout=30)
        if await geo.get_permission_status() not in ALLOWED:
            return "Location permission revoked. Sharing stopped."
        if not visible():
            break
        try:
            ping = device_ping(position)
        except (ValueError, TypeError, OverflowError):
            show("Invalid or stale GPS reading. Retrying.")
            await asyncio.sleep(5)
            continue
        await deliver(ping)
        if not visible():
            break
        await asyncio.sleep(sampling_interval_s(ping.speed))
    return "Sharing stopped. Restart GPS when the ride is visible."
