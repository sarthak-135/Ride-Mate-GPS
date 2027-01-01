"""Validate quick-message broadcasts against authenticated ride alert records."""

from datetime import UTC, datetime
from uuid import UUID

from app.services.ride_service import RideService
from app.services.supabase_client import get_supabase

MESSAGES = {
    "fuel": "Fuel stop!",
    "slow_down": "Slow down!",
    "pull_over": "Pulling over!",
    "wait_up": "Wait for me!",
    "sos": "SOS!",
}


async def post_alert(ride_id: str, uid: str, kind: str) -> str:
    if kind not in MESSAGES or not uid or not await RideService().can_share_location(ride_id, uid):
        raise ValueError("Active membership required")
    client = await get_supabase()
    # Insert policy binds user_id to the authenticated account.
    result = await client.table("ride_alerts").insert({
        "ride_id": ride_id, "user_id": uid, "type": kind, "message": MESSAGES[kind],
    }).execute()
    return str(UUID(result.data[0]["id"]))


async def read_alert(ride_id: str, uid: str, alert_id: str) -> str | None:
    client = await get_supabase()
    result = await (
        client.table("ride_alerts").select("user_id,ride_id,type,created_at")
        .eq("id", alert_id).eq("ride_id", ride_id).limit(1).execute()
    )
    if not result.data:
        return None
    row = result.data[0]
    sender, kind = row["user_id"], row["type"]
    if sender == uid or row["ride_id"] != ride_id or kind not in MESSAGES:
        return None
    age = (datetime.now(UTC) - datetime.fromisoformat(row["created_at"])).total_seconds()
    if not -5 <= age <= 120 or not await RideService().can_share_location(ride_id, sender):
        return None
    return kind
