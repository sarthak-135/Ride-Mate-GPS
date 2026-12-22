"""Ride lifecycle, membership, and join management service."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.models.ride import MARKER_COLOR_PALETTE, Ride, RideMember, RideStop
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

        # Generate unique 6-character code with retry against live DB rows.
        # NOTE: the check must be async (Supabase) so we loop here instead of
        # delegating to the sync generate_unique_join_code helper.
        join_code = ""
        for _ in range(10):
            candidate = generate_unique_join_code(is_taken=lambda _c: False)
            res = (
                await supabase.table("rides")
                .select("id")
                .eq("join_code", candidate)
                .limit(1)
                .execute()
            )
            if not (res.data and len(res.data) > 0):
                join_code = candidate
                break
        if not join_code:
            raise RideError("Could not generate a unique join code, try again.")

        # Encode polyline to string (JSON list of [lat, lng])
        polyline_str = json.dumps(route.polyline)
        instructions_json = [
            {"instruction": s.instruction, "distance_m": s.distance_m, "duration_s": s.duration_s}
            for s in route.steps
        ]

        ride_data: dict[str, Any] = {
            "host_id": host_id,
            "name": name.strip() or "Group Ride",
            "join_code": join_code,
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

        res = await supabase.table("rides").insert(ride_data).execute()
        if not res.data:
            raise RideError("Failed to create ride record.")

        created_ride = Ride.from_dict(res.data[0])

        # Insert stops if any
        if stops:
            stop_rows: list[dict] = []
            for idx, st in enumerate(stops, start=1):
                stop_rows.append(
                    {
                        "ride_id": created_ride.id,
                        "seq": idx,
                        "name": st.name,
                        "lat": st.lat,
                        "lng": st.lng,
                        "stop_type": st.stop_type,
                        "planned_halt_min": st.planned_halt_min,
                        "source": getattr(st, "source", "manual"),
                    }
                )
            if stop_rows:
                await supabase.table("ride_stops").insert(stop_rows).execute()

        # Add host as member #1 with host color
        host_member = {
            "ride_id": created_ride.id,
            "user_id": host_id,
            "role": "host",
            "marker_color": MARKER_COLOR_PALETTE[0],
            "is_online": True,
        }
        await supabase.table("ride_members").insert(host_member).execute()

        return created_ride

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
        """Add user to ride. Rejects if 10 members already joined."""
        supabase = await get_supabase()
        ride, stops, members = await self.get_ride_by_code(join_code)

        # Check if already joined
        for existing in members:
            if existing.user_id == user_id:
                return existing

        # Check 10-member limit
        if len(members) >= 10:
            raise RideFullError("This ride has reached the maximum of 10 riders.")

        # Assign next distinct color
        color_idx = len(members) % len(MARKER_COLOR_PALETTE)
        assigned_color = MARKER_COLOR_PALETTE[color_idx]

        member_data = {
            "ride_id": ride.id,
            "user_id": user_id,
            "role": "member",
            "marker_color": assigned_color,
            "is_online": True,
        }

        res = await supabase.table("ride_members").insert(member_data).execute()
        if not res.data:
            raise RideError("Failed to join ride.")

        return RideMember.from_dict(res.data[0])

    async def start_ride(self, ride_id: str, host_id: str) -> None:
        """Host starts the ride, moving status from draft to active."""
        supabase = await get_supabase()
        await (
            supabase.table("rides")
            .update({"status": "active"})
            .eq("id", ride_id)
            .eq("host_id", host_id)
            .execute()
        )

    async def end_ride(self, ride_id: str, host_id: str) -> None:
        """Host ends the ride."""
        supabase = await get_supabase()
        await (
            supabase.table("rides")
            .update({"status": "ended"})
            .eq("id", ride_id)
            .eq("host_id", host_id)
            .execute()
        )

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
