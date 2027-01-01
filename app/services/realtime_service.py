"""Supabase Realtime broadcast + presence wrapper for one ride channel.

Views call this service — never Supabase directly. All payloads follow
spec section 7 (`ride:{ride_id}` channel, `position` events).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "ride:"
EVENT_POSITION = "position"
EVENT_RIDER_JOINED = "rider_joined"
EVENT_RIDER_LEFT = "rider_left"
EVENT_ALERT = "alert"
EVENT_STOP_REACHED = "stop_reached"
EVENT_RIDE_STARTED = "ride_started"
EVENT_RIDE_ENDED = "ride_ended"

Handler = Callable[[str, dict], None]


def channel_name(ride_id: str) -> str:
    return f"{CHANNEL_PREFIX}{ride_id}"


def build_position_payload(
    user_id: str,
    lat: float,
    lng: float,
    speed: float = 0.0,
    heading: float = 0.0,
    accuracy: float = 0.0,
    ts: str = "",
) -> dict:
    return {
        "event": EVENT_POSITION,
        "user_id": user_id,
        "lat": lat,
        "lng": lng,
        "speed": speed,
        "heading": heading,
        "accuracy": accuracy,
        "ts": ts,
    }


class RealtimeService:
    """Thin wrapper; injectable sender/handler map for tests and offline use."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = {}
        self._joined_channel: str | None = None
        self._channel: Any | None = None
        self._client: Any | None = None

    def on(self, event: str, handler: Handler) -> None:
        self._handlers.setdefault(event, []).append(handler)

    def dispatch(self, event: str, payload: dict) -> None:
        for handler in self._handlers.get(event, []):
            try:
                handler(event, payload)
            except Exception as e:  # noqa: BLE001 — one bad handler must not kill others
                logger.warning("Realtime handler error for %s: %s", event, e)

    async def join(self, ride_id: str) -> str:
        """Join (subscribe to) the ride channel. Returns channel name."""
        name = channel_name(ride_id)
        self._joined_channel = name
        try:
            from app.services.supabase_client import get_supabase

            supabase = await get_supabase()
            self._client = supabase
            self._channel = supabase.channel(name)
            self._channel.on_broadcast(event="*", callback=lambda p: self._on_raw(p))
            await self._channel.subscribe()
        except Exception as e:
            logger.warning("Realtime join failed (offline?): %s", e)
            await self.leave()
        return name

    def _on_raw(self, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        data = payload.get("payload", payload)
        if not isinstance(data, dict):
            return
        event = payload.get("event", data.get("event"))
        if not isinstance(event, str) or data.get("event", event) != event:
            return
        if event == EVENT_RIDE_ENDED:
            self.dispatch(event, {})  # Only a hint to query the database.
        elif event in (EVENT_ALERT, EVENT_POSITION):
            self.dispatch(event, dict(data))

    async def broadcast(self, event: str, payload: dict) -> bool:
        """Best-effort broadcast; False when offline so callers queue instead."""
        if self._channel is None or getattr(self._channel, "is_joined", True) is False:
            return False
        try:
            await self._channel.send_broadcast(event, payload)
            return True
        except Exception as e:
            logger.warning("Realtime broadcast failed, will queue: %s", e)
            return False

    async def leave(self) -> None:
        channel, client = self._channel, self._client
        self._channel = self._client = self._joined_channel = None
        self._handlers.clear()
        if channel is None:
            return
        try:
            if client is not None and hasattr(client, "remove_channel"):
                await client.remove_channel(channel)
            else:
                await channel.unsubscribe()
        except Exception as e:
            logger.warning("Realtime leave error: %s", e)
