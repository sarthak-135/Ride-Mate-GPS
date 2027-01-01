"""Live Ride — shared map, member markers, stops, alerts, actions.

Map rendering uses flet-map (flutter_map raster tiles). When offline, the
map serves cached tiles and members show last-known positions.
Full broadcast/realtime wiring lands incrementally; this view already
handles GPS sampling, ping filtering, stop detection, left-behind
detection, offline queueing, and SOS/stopping alerts.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from math import isfinite
from uuid import UUID

import flet as ft
from flet_geolocator import Geolocator

try:
    import flet_map as fmap
    _HAS_MAP = True
except Exception:  # desktop dev without plugin or version drift
    fmap = None  # type: ignore[assignment]
    _HAS_MAP = False

from app import strings, theme
from app.components import banner, member_chip, primary_button
from app.models.ride import Ride, RideMember, RideStop
from app.nav import go
from app.services.alert_service import (
    LeftBehindDetector,
    RiderProgress,
    StopTracker,
    last_seen_label,
    left_behind_message,
)
from app.services.local_db import LocalDb
from app.services.location_service import LocationService, Ping
from app.services.native_gps import ALLOWED, sample
from app.services.ping_sync import flush_pending
from app.services.quick_messages import MESSAGES, post_alert, read_alert
from app.services.realtime_service import RealtimeService, build_position_payload
from app.services.ride_service import RideService
from app.utils.formatters import format_distance, format_duration, format_speed_ms

S = strings.Strings
_ROUTE = "/live"
STALE_SECONDS = 90  # Three missed stationary samples.


def recent(member: RideMember, now: datetime) -> bool:
    ts = member.last_seen_at
    return (member.left_at is None and ts is not None and ts.utcoffset() is not None
            and -5 <= (now - ts).total_seconds() < STALE_SECONDS)


def apply_position(member: RideMember, payload: dict, now: datetime) -> bool:
    """Reject incomplete fixes, duplicates and older replays before mutating the marker."""
    if member.left_at is not None or payload.get("user_id") != member.user_id:
        return False
    try:
        ts = datetime.fromisoformat(payload["ts"])
        lat, lng = float(payload["lat"]), float(payload["lng"])
        if ts.utcoffset() is None or (ts - now).total_seconds() > 5:
            return False
        if member.last_seen_at is not None and ts <= member.last_seen_at:
            return False
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return False
    except (TypeError, KeyError, ValueError, OverflowError):
        return False
    member.last_lat, member.last_lng = lat, lng
    member.last_seen_at = ts
    member.is_online = recent(member, now)
    return True


def _query(page: ft.Page, key: str, default: str = "") -> str:
    try:
        uri = str(page.route or "")
        if "?" not in uri:
            return default
        for part in uri.split("?", 1)[1].split("&"):
            if "=" in part:
                k, _, v = part.partition("=")
                if k == key:
                    return v
        return default
    except Exception:
        return default


def live_ride_view(page: ft.Page) -> ft.View:
    code = _query(page, "code")
    ride_id = _query(page, "id")
    initial_route = page.route
    sharing_closed = False
    detached = False
    geo = Geolocator()
    gps_task: asyncio.Task | None = None

    def visible() -> bool:
        return (not detached and not sharing_closed and page.app_visible
                and page.route == initial_route)

    async def permitted() -> bool:
        return (visible() and await can_share()
                and await geo.get_permission_status() in ALLOWED and visible())

    def stop_sharing() -> None:
        nonlocal sharing_closed
        sharing_closed = True
        if gps_task is not None and not gps_task.done() and not disposed:
            gps_task.get_loop().call_soon_threadsafe(gps_task.cancel)

    async def can_share() -> bool:
        ride = state["ride"]
        if (detached or sharing_closed or page.route != initial_route or not state["uid"]
                or not ride_id or not ride or ride.id != ride_id or ride.status != "active"):
            return False
        try:
            active = await svc.can_share_location(ride_id, state["uid"])
        except Exception:
            # A disconnected client cannot know whether the host ended the ride.
            return False
        if not active:
            await check_end(inactive=True)
            return False
        return not detached and not sharing_closed and page.route == initial_route

    svc = RideService()
    rt = RealtimeService()
    loc = LocationService()
    detector = LeftBehindDetector()
    db: LocalDb | None = None
    disposed = False
    bootstrap_task: asyncio.Task | None = None
    watcher: asyncio.Task | None = None
    checking = asyncio.Lock()

    async def check_end(inactive: bool = False) -> None:
        # An event is only a hint. Re-read the exact ride even for nested broadcasts.
        if (checking.locked() and not inactive) or disposed or detached:
            return
        if page.route != initial_route:
            return
        async with checking:
            if disposed or detached:
                return
            try:
                status = await asyncio.wait_for(svc.ride_status(ride_id), timeout=8)
            except Exception:
                return  # Retry on the next poll after an outage.
            if disposed or detached or page.route != initial_route:
                return
            if status == "ended":
                await dispose()
                if not detached and page.route == initial_route:
                    go(page, f"/summary?code={code}&id={ride_id}")
            elif status == "cancelled":
                await dispose()
                if not detached and page.route == initial_route:
                    go(page, "/home")
            elif inactive:
                await dispose()

    async def watch_status() -> None:
        nonlocal watcher
        watcher = asyncio.current_task()
        try:
            while not detached and not disposed and page.route == initial_route:
                await check_end()
                if not disposed and not detached and page.route == initial_route:
                    render_members(state["members"])
                    page.update()
                    await asyncio.sleep(15)
        finally:
            watcher = None

    async def dispose() -> None:
        nonlocal disposed
        if disposed:
            return
        disposed = True
        stop_sharing()
        current = asyncio.current_task()
        pending = [task for task in (bootstrap_task, gps_task, watcher)
                   if task and task is not current and not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        try:
            await rt.leave()
        finally:
            if db is not None:
                db.close()

    state: dict = {"ride": None, "stops": [], "members": [],
                   "uid": None, "trackers": {}, "muted": False, "offline": False,
                   "my_route": None, "map_mode": "street", "speeds": {},
                   "last_route_at": None, "last_route_point": None}

    # Rollout-style one-tap messages (no typing with gloves on).
    QUICK_COMMS: list[tuple[str, str]] = [
        ("Fuel stop", "fuel"),
        ("Slow down", "slow_down"),
        ("Pulling over", "pull_over"),
        ("Wait for me", "wait_up"),
    ]
    SAT_TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/"
                 "World_Imagery/MapServer/tile/{z}/{y}/{x}")
    REROUTE_OFF_M = 150.0
    REROUTE_MIN_S = 30.0
    REROUTE_MIN_MOVE_M = 500.0

    status_line = ft.Text(f"Ride {code}", color=theme.TEXT_SECONDARY, size=12)
    next_turn = ft.Text("Calculating route…", size=14, weight=ft.FontWeight.BOLD)
    stats_line = ft.Text("", size=12, color=theme.TEXT_SECONDARY)
    members_row = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
    stops_col = ft.Column(spacing=6)
    alerts_col = ft.Column(spacing=6)
    offline_tag = banner(S.LIVE_RIDE_OFFLINE_MODE, kind="offline")
    offline_tag.visible = False

    from app.config import settings as _settings

    def _tile_layer() -> fmap.TileLayer:
        template = SAT_TILES if state.get("map_mode") == "satellite" else None
        return fmap.TileLayer(
            url_template=template or _settings.tile_url_template,
            subdomains=["a", "b", "c", "d"],
            user_agent_package_name="dev.ridemate.app",
        )

    def _route_coords() -> list:
        import json

        ride: Ride | None = state.get("ride")
        if ride is None or not ride.route_polyline:
            return []
        try:
            pts = json.loads(ride.route_polyline)
        except Exception:
            return []
        return [fmap.MapLatitudeLongitude(float(p[0]), float(p[1])) for p in pts]

    def _stop_markers() -> list:
        out: list = []
        for st in state.get("stops", []):
            out.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(st.lat, st.lng),
                    content=ft.Container(
                        width=32,
                        height=32,
                        border_radius=theme.RADIUS_PILL,
                        bgcolor=theme.SURFACE,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(icon=ft.Icons.LOCATION_ON,
                                        color=theme.ACCENT, size=20),
                    ),
                )
            )
        return out

    def _member_markers() -> list:
        out: list = []
        for m in state.get("members", []):
            if m.last_lat is None or m.last_lng is None:
                continue
            out.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(m.last_lat, m.last_lng),
                    content=ft.Container(
                        width=32,
                        height=32,
                        border_radius=theme.RADIUS_PILL,
                        bgcolor=m.marker_color,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Text(
                            (m.display_name[:1].upper() if m.display_name else "?"),
                            color=theme.ON_ACCENT,
                            weight=ft.FontWeight.BOLD,
                            size=14,
                        ),
                    ),
                )
            )
        return out

    def build_map() -> ft.Control:
        """Build the whole Map fresh — layers aren't reactive, so rebuild instead."""
        if not _HAS_MAP:
            return ft.Container(
                expand=True,
                bgcolor=theme.SURFACE,
                alignment=ft.Alignment.CENTER,
                content=ft.Text("Map preview unavailable on this build.\n"
                                + S.ABOUT_ATTRIBUTION,
                                text_align=ft.TextAlign.CENTER,
                                color=theme.TEXT_SECONDARY),
            )
        layers: list = [_tile_layer()]
        coords = _route_coords()
        if coords:
            # Shared group route, faint — each rider's OWN route is bold.
            layers.append(
                fmap.PolylineLayer(
                    polylines=[
                        fmap.PolylineMarker(
                            coordinates=coords,
                            color=theme.OFFLINE,
                            stroke_width=3.0,
                        )
                    ],
                )
            )
        my_route = state.get("my_route")
        if my_route is not None and getattr(my_route, "polyline", None):
            mine = [fmap.MapLatitudeLongitude(lat, lng) for lat, lng in my_route.polyline]
            if mine:
                layers.append(
                    fmap.PolylineLayer(
                        polylines=[
                            fmap.PolylineMarker(
                                coordinates=mine,
                                color=theme.ACCENT,
                                stroke_width=6.0,
                            )
                        ],
                    )
                )
        markers = _stop_markers() + _member_markers()
        if markers:
            layers.append(fmap.MarkerLayer(markers=markers))
        ride: Ride | None = state.get("ride")
        center = fmap.MapLatitudeLongitude(12.9716, 77.5946)
        if state.get("my_lat") is not None:
            center = fmap.MapLatitudeLongitude(state["my_lat"], state["my_lng"])
        elif ride is not None and ride.start_lat:
            center = fmap.MapLatitudeLongitude(ride.start_lat, ride.start_lng)
        return fmap.Map(
            expand=True,
            initial_center=center,
            initial_zoom=13,
            layers=layers,
        )

    map_holder = ft.Container(height=320, content=build_map())

    def rebuild_map() -> None:
        map_holder.content = build_map()
        page.update()

    def render_members(members: list[RideMember]) -> None:
        members_row.controls.clear()
        now = datetime.now(UTC)
        for m in members:
            m.is_online = recent(m, now)
            detail = format_speed_ms(0)
            if m.last_lat is not None and state.get("my_lat") is not None:
                from app.utils.geo import haversine

                d = haversine(state["my_lat"], state["my_lng"], m.last_lat, m.last_lng)
                detail = format_distance(d)
            if not m.is_online:
                detail += f" • {last_seen_label(m.last_seen_at, now)}"
            eta = member_eta_text(m) if m.is_online else ""
            if eta:
                detail += f" • {eta}"
            members_row.controls.append(
                member_chip(m.display_name, detail, m.marker_color, online=m.is_online)
            )

    def render_stops(stops: list[RideStop]) -> None:
        from app.components import stop_card

        stops_col.controls.clear()
        for st in stops:
            reached = st.reached_at is not None
            stops_col.controls.append(
                stop_card(st.name, f"{st.stop_type} • {st.planned_halt_min} min"
                                   + (" • reached" if reached else ""), reached=reached)
            )

    def refresh_map_overlays() -> None:
        """Rebuild the map with current route + markers (layers aren't reactive)."""
        rebuild_map()

    def push_alert(text: str, kind: str = "info") -> None:
        alerts_col.controls.insert(0, banner(text, kind=kind))
        alerts_col.controls = alerts_col.controls[:4]
        page.update()

    async def bootstrap() -> None:
        nonlocal bootstrap_task, db
        if detached or disposed:
            return
        bootstrap_task = asyncio.current_task()
        from app.services.auth_service import AuthService

        try:
            db = LocalDb()
            state["uid"] = await AuthService().get_current_user_id()
            ride, stops, members = await svc.get_ride_by_code(code)
            if detached or disposed:
                return
            state["ride"] = ride
            state["stops"] = stops
            members = [m for m in members if m.left_at is None]
            state["members"] = members
            state["trackers"] = {s.id or s.name: StopTracker(s.lat, s.lng) for s in stops}
            render_members(members)
            render_stops(stops)
            ride_obj: Ride = ride
            if ride_obj.route_instructions:
                first = ride_obj.route_instructions[0]
                if isinstance(first, dict):
                    nxt = first.get("instruction", "Follow route")
                else:
                    nxt = str(first)
                next_turn.value = str(nxt)
            stats_line.value = (f"{format_distance(ride_obj.total_distance_m)} • "
                                f"{format_duration(ride_obj.est_duration_s)}")
            if _HAS_MAP and ride_obj.start_lat:
                pass  # center is set inside build_map() from state
            rebuild_map()
            status_line.value = f"{ride_obj.name} • {code}"
            if ride.id != ride_id or ride.status != "active":
                stop_sharing()
                raise ValueError("This ride is not active.")
            await rt.join(ride_id)
            if detached or disposed:
                return
            # Untrusted messages only trigger a fresh database check.
            rt.on("ride_ended", lambda *_: page.run_task(check_end))
            if state["uid"] and state["uid"] == ride.host_id:
                actions.controls.append(primary_button(S.LIVE_RIDE_END, end, danger=True))
            page.run_task(watch_status)
            rt.on("position", lambda _e, p: page.run_task(on_remote_position, p))
            rt.on("alert", lambda _e, p: page.run_task(receive_alert, p))
            page.update()
        except Exception as ex:
            await dispose()
            if not detached:
                status_line.value = f"Error: {ex}"
                page.update()
        finally:
            bootstrap_task = None

    async def on_remote_position(payload: dict) -> None:
        if detached or disposed:
            return
        uid = payload.get("user_id")
        if not isinstance(uid, str) or uid == state["uid"]:
            return
        member = next((m for m in state["members"] if m.user_id == uid), None)
        if not member or not apply_position(member, payload, datetime.now(UTC)):
            return
        speed = payload.get("speed")
        state["speeds"][uid] = (
            float(speed) if isinstance(speed, (float, int)) and 0 <= speed <= 100
            and isfinite(speed) else 0.0
        )
        render_members(state["members"])
        refresh_map_overlays()
        if member.is_online:
            check_left_behind()
        page.update()

    def check_left_behind() -> None:
        ride: Ride | None = state["ride"]
        if ride is None or not state["members"]:
            return
        poly: list[tuple[float, float]] = []
        try:
            import json

            raw = ride.route_polyline
            pts = json.loads(raw) if raw else []
            poly = [(float(p[0]), float(p[1])) for p in pts]
        except Exception:
            return
        if len(poly) < 2:
            return
        riders = [RiderProgress(user_id=m.user_id, display_name=m.display_name,
                                lat=m.last_lat,
                                lng=m.last_lng)
                  for m in state["members"]
                  if m.is_online and m.last_lat is not None and m.last_lng is not None]
        for a in detector.check(riders, poly, datetime.now(UTC),
                                total_route_m=ride.total_distance_m):
            push_alert(left_behind_message(a.lagging_name, a.gap_m), "danger")

    async def maybe_reroute(lat: float, lng: float) -> bool:
        """Rollout-style own-route: my turn-by-turn from where I actually am.

        Computes on first fix, then re-routes when I'm >150m off my route
        (missed turn) or >500m from the last routing point, at most every 30s.
        Returns True when the map should rebuild.
        """
        from datetime import timedelta

        from app.services.maps.routing import RoutingService
        from app.utils.geo import haversine, point_to_polyline_progress

        ride: Ride | None = state.get("ride")
        if ride is None or not ride.dest_lat:
            return False
        now = datetime.now(UTC)
        my_route = state.get("my_route")
        need = my_route is None
        if not need and my_route is not None and len(my_route.polyline) >= 2:
            _frac, off_m = point_to_polyline_progress(lat, lng, my_route.polyline)
            if off_m > REROUTE_OFF_M:
                need = True
        if not need and state.get("last_route_point") is not None:
            plat, plng = state["last_route_point"]
            moved = haversine(lat, lng, plat, plng)
            last_at = state.get("last_route_at")
            old_enough = last_at is None or (now - last_at) >= timedelta(seconds=REROUTE_MIN_S)
            if moved > REROUTE_MIN_MOVE_M and old_enough:
                need = True
        if not need:
            return False
        try:
            route = await RoutingService().calculate_route(
                [(lat, lng), (ride.dest_lat, ride.dest_lng)]
            )
        except Exception:
            return False
        state["my_route"] = route
        state["last_route_at"] = now
        state["last_route_point"] = (lat, lng)
        if route.steps:
            next_turn.value = route.steps[0].instruction
        return True

    def member_eta_text(m: RideMember) -> str:
        """Per-rider ETA chip (Rollout-style group ETAs)."""
        ride: Ride | None = state.get("ride")
        if ride is None or m.last_lat is None or m.last_lng is None:
            return ""
        try:
            import json

            from app.utils.geo import point_to_polyline_progress

            pts = json.loads(ride.route_polyline) if ride.route_polyline else []
            poly = [(float(p[0]), float(p[1])) for p in pts]
            if len(poly) < 2:
                return ""
            frac, _ = point_to_polyline_progress(m.last_lat, m.last_lng, poly)
            remaining = max(0.0, ride.total_distance_m * (1.0 - frac))
            speed = state.get("speeds", {}).get(m.user_id, 0.0)
            if speed < 1.0:
                return f"{format_distance(remaining)} to go"
            return f"ETA {format_duration(remaining / speed)}"
        except Exception:
            return ""

    async def on_my_fix(ping: Ping) -> None:
        if not await permitted():
            return
        lat, lng, speed = ping.lat, ping.lng, ping.speed
        if not loc.offer(ping):
            return
        state["my_lat"], state["my_lng"] = lat, lng
        if state.get("uid"):
            state.setdefault("speeds", {})[state["uid"]] = speed
        for rider in state["members"]:
            if rider.user_id == state["uid"]:
                rider.last_lat, rider.last_lng = lat, lng
                rider.last_seen_at = ping.ts
                rider.is_online = True
                break
        render_members(state["members"])
        refresh_map_overlays()
        rerouted = await maybe_reroute(lat, lng)
        stats = loc.stats()
        if state["ride"]:
            remaining = state["ride"].total_distance_m - stats.distance_m
            eta_s = remaining / max(speed, 1)
            stats_line.value = (f"{format_distance(stats.distance_m)} • "
                                f"{format_speed_ms(speed)} • {S.LIVE_RIDE_ETA}: "
                                f"{format_duration(eta_s)}")
        # Stop arrival detection.
        for key, tracker in state["trackers"].items():
            evt = tracker.update(lat, lng, datetime.now(UTC))
            if evt == "arrived" and not state["muted"]:
                push_alert(S.ALERT_STOP_REACHED.format(stop_name=key), "success")
                if not await permitted():
                    return
                await rt.broadcast("stop_reached", {"stop": key})
        # Broadcast or queue offline.
        if not await permitted():
            return
        payload = build_position_payload(state["uid"] or "me", lat, lng,
                                         speed=speed, accuracy=ping.accuracy,
                                         ts=ping.ts.isoformat())
        ok = await rt.broadcast("position", payload)
        state["offline"] = not ok
        gps_status.value = "GPS sent to ride." if ok else "GPS on. Delivery unavailable."
        offline_tag.visible = not ok or state.get("backlog", False)
        if not ok and db is not None and await permitted():
            db.queue_ping(ride_id, state["uid"], lat, lng, speed,
                          accuracy=ping.accuracy, recorded_at=ping.ts.isoformat())
        if rerouted:
            rebuild_map()
        page.update()

    seen_alerts: set[str] = set()

    async def receive_alert(payload: dict) -> None:
        if disposed or detached or payload.get("ride_id") != ride_id or not state["uid"]:
            return
        try:
            key = str(UUID(str(payload["alert_id"])))
            if key in seen_alerts:
                return
            kind = await read_alert(ride_id, state["uid"], key)
        except Exception:
            return  # Unverified messages must not trigger rider alerts.
        if kind and key not in seen_alerts and not disposed and not detached:
            seen_alerts.add(key)
            push_alert(MESSAGES[kind], "danger" if kind == "sos" else "info")

    async def send_alert(alert_type: str, message: str) -> None:
        if disposed or detached:
            return
        try:
            key = await post_alert(ride_id, state["uid"], alert_type)
            if disposed or detached:
                return
            sent = await rt.broadcast("alert", {"ride_id": ride_id, "alert_id": key})
        except Exception:
            sent = False
        if not detached and not disposed:
            if sent:
                push_alert(message + " • Delivery unconfirmed", "info")
            else:
                push_alert("Alert unavailable. Contact riders directly when safe.", "danger")

    async def leave(_e: ft.ControlEvent) -> None:
        await dispose()
        go(page, "/home")

    ending = False

    async def end(_e: ft.ControlEvent) -> None:
        nonlocal ending
        from app.services.auth_service import AuthService

        if ending or disposed or detached or not ride_id or page.route != initial_route:
            return
        ending = True
        try:
            try:
                uid = await AuthService().get_current_user_id()
                ride = state["ride"]
                if (not uid or not ride or uid != state["uid"] or uid != ride.host_id
                        or ride.id != ride_id or disposed or detached
                        or page.route != initial_route):
                    return
                confirmed = await svc.end_ride(ride_id, uid)
            except Exception:
                confirmed = False
            if disposed or detached or page.route != initial_route:
                return
            if confirmed is not True:
                push_alert("Could not confirm the ride ended. Check its status before retrying.",
                           "danger")
                return
            stop_sharing()
            try:
                await rt.broadcast("ride_ended", {"ride_id": ride_id})
            finally:
                await dispose()
            if not detached and page.route == initial_route:
                go(page, f"/summary?code={code}&id={ride_id}")
        finally:
            ending = False

    def show_gps(message: str) -> None:
        gps_status.value = message
        page.update()

    async def replay_queue() -> None:
        if db is None or not state["uid"] or not visible():
            return
        try:
            # Bound catch-up work so a long queue cannot starve new measurements.
            synced = await asyncio.wait_for(
                flush_pending(db, ride_id, state["uid"], permitted, visible), timeout=5,
            )
        except TimeoutError:
            synced = False
        if visible():
            state["backlog"] = not synced
            offline_tag.visible = not synced
            page.update()

    async def toggle_gps(_e: ft.ControlEvent) -> None:
        nonlocal gps_task
        if gps_task is not None:
            gps_task.cancel()
            return
        gps_task = asyncio.current_task()
        gps_button.content.value = "Stop GPS"
        result = "Location sharing stopped."
        try:
            show_gps("Checking ride access and location permission…")
            result = await sample(geo, visible, can_share, on_my_fix, show_gps, replay_queue)
        except asyncio.CancelledError:
            pass
        except Exception:
            result = "GPS unavailable. Check location settings and connection, then retry."
        finally:
            gps_task = None
            gps_button.content.value = "Share GPS"
            if not detached and page.route == initial_route:
                show_gps(result)

    class LiveView(ft.View):
        def will_unmount(self):
            nonlocal detached
            detached = True
            if not disposed:
                page.run_task(dispose)
            super().will_unmount()

    gps_button = primary_button("Share GPS", toggle_gps)
    gps_status = ft.Text("GPS off. Sharing sends locations to riders and route services. "
                         "Unsent fixes are stored locally and synced when sharing resumes.")

    async def toggle_map_mode(_e: ft.ControlEvent) -> None:
        state["map_mode"] = "satellite" if state.get("map_mode") == "street" else "street"
        rebuild_map()

    def quick_btn(label: str, atype: str) -> ft.FilledButton:
        async def _send(_e: ft.ControlEvent) -> None:
            await send_alert(atype, f"{label}!")
        return primary_button(label, _send)

    actions = ft.Row(
        spacing=8,
        scroll=ft.ScrollMode.AUTO,
        controls=[
            gps_button,
            primary_button("Satellite", toggle_map_mode),
            *[quick_btn(label, atype) for label, atype in QUICK_COMMS],
            primary_button(S.LIVE_RIDE_SOS,
                           lambda e: page.run_task(send_alert, "sos", "SOS!"), danger=True),
            primary_button(S.LIVE_RIDE_LEAVE, leave),

        ],
    )

    page.run_task(bootstrap)
    return LiveView(
        route=_ROUTE,
        bgcolor=theme.BG,
        padding=theme.SPACING_S,
        appbar=ft.AppBar(
            title=ft.Text(S.LIVE_RIDE_TITLE, weight=ft.FontWeight.BOLD),
            bgcolor=theme.SURFACE,
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=leave),
        ),
        controls=[
            status_line,
            next_turn,
            stats_line,
            offline_tag,
            map_holder,
            ft.TextButton("Refresh map", on_click=lambda _: rebuild_map()),
            ft.Text("Riders", weight=ft.FontWeight.BOLD),
            members_row,
            ft.Text("Stops", weight=ft.FontWeight.BOLD),
            stops_col,
            alerts_col,
            gps_status,
            actions,
            ft.Text(S.ABOUT_ATTRIBUTION, size=10, color=theme.TEXT_SECONDARY),
        ],
        scroll=ft.ScrollMode.ADAPTIVE,
    )
