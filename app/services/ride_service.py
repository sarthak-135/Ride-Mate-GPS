"""Ride lifecycle, membership, and join management service."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.models.ride import Ride, RideMember, RideStop
from app.models.route import RouteResult, StopSuggestion, Waypoint
from app.services.supabase_client import get_supabase
from app.utils.codes import generate_unique_join_code
from app.utils.formatters import is_valid_join_code

logger = logging.getLogger(__name__)


class RideError(Exception):
    """Base exception for ride errors."""


class RideFullError(RideError):
    """Raised when attempting to join a ride that has reached 10 members."""


class RideNotFoundError(RideError):
    """Raised when a join code does not match any ride."""


class RideEndedError(RideError):
    """Raised when attempting to join a ride that has already ended or cancelled."""


class ActiveRideExistsError(RideError):
    """Raised when host already has an active or draft ride."""


class RideService:
    """Manages ride creation, member joining, status changes, and queries."""

    async def create_ride(
        self,
        host_id: str,
        name: str,
        start: Waypoint,
        destination: Waypoint,
        route: RouteResult,
        stops: list[StopSuggestion | RideStop] | None = None,
        is_offline_ready: bool = False,
    ) -> Ride:
        """Create a new ride, generate join code, save route and stops, add host as member."""
        supabase = await get_supabase()

        # Enforce rule: One active ride per host at a time
        active_check = (
            await supabase.table("rides")
            .select("id")
            .eq("host_id", host_id)
            .in_("status", ["draft", "active"])
            .execute()
        )
        if active_check.data and len(active_check.data) > 0:
            raise ActiveRideExistsError(
                "You already have an active ride in progress. End it before creating a new one."
            )

        # Encode polyline to string (JSON list of [lat, lng])
        polyline_str = json.dumps(route.polyline)
        instructions_json = [
            {"instruction": s.instruction, "distance_m": s.distance_m, "duration_s": s.duration_s}
            for s in route.steps
        ]

        ride_data: dict[str, Any] = {
            "host_id": host_id,
            "name": name.strip() or "Group Ride",
            "status": "draft",
            "start_name": start.name,
            "start_lat": start.lat,
            "start_lng": start.lng,
            "dest_name": destination.name,
            "dest_lat": destination.lat,
            "dest_lng": destination.lng,
            "route_polyline": polyline_str,
            "route_instructions": instructions_json,
            # Rides columns are integer — floats like 15000.0 are rejected.
            "total_distance_m": int(route.distance_m),
            "est_duration_s": int(route.duration_s),
            "max_members": 10,
            "is_offline_ready": is_offline_ready,
        }

        stop_rows = [
            {
                "name": st.name, "lat": st.lat, "lng": st.lng,
                "stop_type": st.stop_type, "planned_halt_min": st.planned_halt_min,
                "source": getattr(st, "source", "manual"),
            }
            for st in stops or []
        ]
        for _ in range(10):
            code = generate_unique_join_code(is_taken=lambda _c: False)
            result = await supabase.rpc(
                "create_ride_with_stops",
                {"p_ride": {**ride_data, "join_code": code}, "p_stops": stop_rows},
            ).execute()
            row = result.data or {}
            if row.get("error") == "code_taken":
                continue
            if row.get("error") == "already_open":
                raise ActiveRideExistsError("End your existing ride before creating another.")
            if not row.get("id"):
                raise RideError("Failed to create ride.")
            return Ride.from_dict(row)
        raise RideError("Could not generate a unique join code, try again.")

    async def preview_invite(self, join_code: str) -> str:
        """Preview a name without accessing the member-only ride details."""
        code = join_code.strip().upper()
        if not is_valid_join_code(code):
            raise RideNotFoundError("Invalid or expired invite.")
        client = await get_supabase()
        response = await client.rpc("preview_invite", {"p_code": code}).execute()
        if not response.data:
            raise RideNotFoundError("Invalid or expired invite.")
        return response.data[0]["name"]

    async def get_ride_by_code(
        self, join_code: str,
    ) -> tuple[Ride, list[RideStop], list[RideMember]]:
        """Lookup ride by 6-char code, with its ordered stops and joined members."""
        supabase = await get_supabase()
        code_clean = join_code.strip().upper()

        res = (
            await supabase.table("rides")
            .select("*, profiles!rides_host_id_fkey(display_name, avatar_url)")
            .eq("join_code", code_clean)
            .limit(1)
            .execute()
        )

        if not res.data or len(res.data) == 0:
            raise RideNotFoundError("Invalid ride code. Please verify and try again.")

        ride_row = res.data[0]
        ride = Ride.from_dict(ride_row)

        if ride.status in ("ended", "cancelled"):
            raise RideEndedError("This ride has already concluded.")

        return await self._load_details(ride)

    async def ride_status(self, ride_id: str) -> str | None:
        """Use the authenticated database view, never a peer's status claim."""
        client = await get_supabase()
        result = await client.table("rides").select("status").eq("id", ride_id).limit(1).execute()
        return result.data[0]["status"] if result.data else None

    async def ended_summary(self, ride_id: str) -> tuple[Ride, list[RideStop], list[RideMember]]:
        """Read an ended ride by immutable ID under existing row policies."""
        client = await get_supabase()
        result = await client.table("rides").select("*").eq("id", ride_id).limit(1).execute()
        if not result.data or result.data[0].get("status") != "ended":
            raise RideNotFoundError("Ended ride unavailable. Check access and try again.")
        return await self._load_details(Ride.from_dict(result.data[0]))

    async def _load_details(self, ride: Ride) -> tuple[Ride, list[RideStop], list[RideMember]]:
        supabase = await get_supabase()
        # Fetch stops ordered by seq
        stops_res = (
            await supabase.table("ride_stops")
            .select("*")
            .eq("ride_id", ride.id)
            .order("seq")
            .execute()
        )
        stops = [RideStop.from_dict(s) for s in (stops_res.data or [])]
        ride.stops = stops

        # Fetch members with their profile info
        members_res = (
            await supabase.table("ride_members")
            .select("*, profiles(display_name, avatar_url, vehicle_type)")
            .eq("ride_id", ride.id)
            .order("joined_at")
            .execute()
        )
        members = [RideMember.from_dict(m) for m in (members_res.data or [])]
        ride.members = members

        return ride, stops, members

    async def join_ride(self, join_code: str, user_id: str) -> RideMember:
        """The database derives the rider from the authenticated session."""
        code = join_code.strip().upper()
        if not is_valid_join_code(code):
            raise RideNotFoundError("Invalid or expired invite.")
        client = await get_supabase()
        response = await client.rpc("join_invite", {"p_code": code}).execute()
        row = response.data or {}
        if row.get("error") == "full":
            raise RideFullError("This ride has reached its rider limit.")
        if row.get("error") == "left":
            raise RideError("You previously left this ride. Contact the host.")
        if row.get("error") or not row.get("ride_id"):
            raise RideNotFoundError("Invalid or expired invite.")
        if row.get("user_id") != user_id:
            raise RideError("Your session changed. Check your signed-in account.")
        return RideMember.from_dict(row)

    async def can_share_location(self, ride_id: str, user_id: str) -> bool:
        """Verify current membership and ride state in a single database read."""
        supabase = await get_supabase()
        result = (
            await supabase.table("ride_members")
            .select("left_at, rides!inner(status)")
            .eq("ride_id", ride_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not result.data:
            return False
        row = result.data[0]
        return row["left_at"] is None and (row.get("rides") or {}).get("status") == "active"

    async def start_ride(self, ride_id: str, host_id: str) -> None:
        """Host starts the ride, moving status from draft to active."""
        supabase = await get_supabase()
        await (
            supabase.table("rides")
            .update({"status": "active"})
            .eq("status", "draft")
            .eq("id", ride_id)
            .eq("host_id", host_id)
            .execute()
        )

    async def end_ride(self, ride_id: str, host_id: str) -> bool:
        """Confirm one authorized transition. RLS can silently filter an update."""
        if not ride_id or not host_id:
            raise RideError("Missing ride or host identity.")
        supabase = await get_supabase()
        result = await (
            supabase.table("rides")
            .update({"status": "ended"})
            .eq("id", ride_id)
            .eq("host_id", host_id)
            .in_("status", ["draft", "active"])
            .execute()
        )
        rows = result.data
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise RideError("Ride end was not confirmed. Refresh the ride before retrying.")
        row = rows[0]
        if (row.get("id"), row.get("host_id"), row.get("status")) != (ride_id, host_id, "ended"):
            raise RideError("Unexpected ride update. Refresh to check its status.")
        return True

    async def delete_ride(self, ride_id: str, host_id: str) -> None:
        """Host permanently deletes a ride (stops/members/pings cascade)."""
        supabase = await get_supabase()
        await (
            supabase.table("rides")
            .delete()
            .eq("id", ride_id)
            .eq("host_id", host_id)
            .execute()
        )

    async def leave_ride(self, ride_id: str, user_id: str) -> None:
        """Member leaves a ride (marks left_at; host must delete/end instead)."""
        supabase = await get_supabase()
        from datetime import UTC, datetime

        await (
            supabase.table("ride_members")
            .update({"left_at": datetime.now(UTC).isoformat(), "is_online": False})
            .eq("ride_id", ride_id)
            .eq("user_id", user_id)
            .execute()
        )

    async def get_active_ride_for_user(self, user_id: str) -> Ride | None:
        """Check if user has an active ride in progress."""
        supabase = await get_supabase()
        res = (
            await supabase.table("ride_members")
            .select("ride_id, rides(*)")
            .eq("user_id", user_id)
            .eq("rides.status", "active")
            .limit(1)
            .execute()
        )
        if res.data and len(res.data) > 0 and res.data[0].get("rides"):
            return Ride.from_dict(res.data[0]["rides"])
        return None

    async def get_my_open_ride(self, user_id: str) -> Ride | None:
        """Newest draft/active ride where the user is host or member.

        Powers the Home "current ride" banner so an unfinished ride is
        always visible and rejoinable instead of silently blocking create.
        """
        supabase = await get_supabase()
        res = (
            await supabase.table("rides")
            .select("*")
            .eq("host_id", user_id)
            .in_("status", ["draft", "active"])
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if res.data:
            return Ride.from_dict(res.data[0])
        mem = (
            await supabase.table("ride_members")
            .select("ride_id, rides(*)")
            .eq("user_id", user_id)
            .limit(25)
            .execute()
        )
        for row in mem.data or []:
            ride = row.get("rides") or {}
            if ride.get("status") in ("draft", "active"):
                return Ride.from_dict(ride)
        return None
