"""Replay queued measurements to history without presenting them as live movement."""

import asyncio
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from app.services.local_db import LocalDb, QueuedPing
from app.services.supabase_client import get_supabase


async def persist(ping: QueuedPing) -> bool:
    ts = datetime.fromisoformat(ping.recorded_at)
    if ts.utcoffset() is None:
        return False
    stamp = ts.astimezone(UTC).isoformat()
    # Stable across process restarts and lost insert responses.
    key = str(uuid5(NAMESPACE_URL, f"ridemate/{ping.ride_id}/{ping.user_id}/{stamp}"))
    row = dict(id=key, ride_id=ping.ride_id, user_id=ping.user_id, recorded_at=stamp,
               lat=ping.lat, lng=ping.lng, speed=ping.speed, heading=ping.heading,
               accuracy=ping.accuracy)
    client = await get_supabase()
    result = await client.table("location_pings").upsert(
        row, on_conflict="id", ignore_duplicates=True,
    ).execute()
    if not result.data:
        # ON CONFLICT DO NOTHING returns no representation. Verify the previous write.
        result = await client.table("location_pings").select(
            "id,ride_id,user_id,recorded_at,lat,lng"
        ).eq("id", key).limit(1).execute()
    if not result.data:
        return False
    saved = result.data[0]
    return (all(saved.get(k) == row[k] for k in ("id", "ride_id", "user_id", "lat", "lng"))
            and datetime.fromisoformat(saved["recorded_at"]) == ts)


async def flush_pending(db: LocalDb, ride_id: str, uid: str, allowed, visible) -> bool:
    """One bounded FIFO batch per foreground sampling cycle. Stop on the first failure."""
    for ping in db.rider_queue(ride_id, uid):
        if not visible() or not await allowed() or not visible():
            return False
        try:
            if not await asyncio.wait_for(persist(ping), 5) or not visible():
                return False
        except Exception:
            return False
        db.acknowledge(ping)
    return not db.rider_queue(ride_id, uid)
