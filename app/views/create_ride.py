"""Create Ride — Google-Maps-style planner.

Map-first flow: see your live location, tap the map (or search) to set
start/destination, pick car/bike/cycle and watch the route + ETA
re-evaluate, accept auto-suggested stops, then create and get the join code.
"""

from __future__ import annotations

import flet as ft

try:
    import flet_map as fmap

    _HAS_MAP = True
except Exception:
    fmap = None  # type: ignore[assignment]
    _HAS_MAP = False

try:
    import flet_geolocator as fg

    _HAS_GEO = True
except Exception:
    fg = None  # type: ignore[assignment]
    _HAS_GEO = False

from app import strings, theme
from app.components import primary_button
from app.config import settings as _settings
from app.models.route import RouteResult, StopSuggestion, Waypoint
from app.nav import go
from app.services.auth_service import AuthService
from app.services.maps.geocoding import GeocodingService
from app.services.maps.routing import TRAVEL_MODES, RoutingService
from app.services.maps.stop_suggester import StopSuggesterService
from app.services.ride_service import RideService

S = strings.Strings
_CREATE_RIDE_ROUTE = "/create_ride"

MODE_ICONS = {
    "car": ft.Icons.DIRECTIONS_CAR,
    "bike": ft.Icons.TWO_WHEELER,
    "cycle": ft.Icons.DIRECTIONS_BIKE,
}


def create_ride_view(page: ft.Page) -> ft.View:
    auth = AuthService()
    geocoder = GeocodingService()
    router = RoutingService()
    suggester = StopSuggesterService(geocoder=geocoder)
    ride_svc = RideService()

    if _HAS_GEO:
        # NOTE: the Geolocator service control is not recognized by the
        # flet-desktop client ("Unknown control") — only mount it on mobile,
        # where GPS exists. Desktop uses search/tap-to-set instead.
        try:
            if str(page.platform).lower() in ("android", "ios"):
                geo = fg.Geolocator()
                page.overlay.append(geo)
            else:
                geo = None
        except Exception:
            geo = None
    else:
        geo = None

    # State
    start_point: list[Waypoint | None] = [None]
    dest_point: list[Waypoint | None] = [None]
    my_pos: list[tuple[float, float] | None] = [None]
    calculated_route: list[RouteResult | None] = [None]
    accepted_stops: list[StopSuggestion] = []
    suggested_stops: list[StopSuggestion] = []
    mode = ["car"]
    tap_target = [None]  # "start" | "dest" | None

    ride_name_input = ft.TextField(
        label=S.CREATE_RIDE_NAME,
        value="Weekend Group Ride",
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    start_search_input = ft.TextField(
        label=S.CREATE_RIDE_START,
        hint_text=S.CREATE_RIDE_SEARCH_PLACE,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    start_results_col = ft.Column(visible=False, spacing=4)
    dest_search_input = ft.TextField(
        label=S.CREATE_RIDE_DESTINATION,
        hint_text=S.CREATE_RIDE_SEARCH_PLACE,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    dest_results_col = ft.Column(visible=False, spacing=4)

    summary_text = ft.Text("", size=14, color=theme.ACCENT, weight=ft.FontWeight.W_500)
    stops_list_col = ft.Column(spacing=6)
    suggested_stops_col = ft.Column(spacing=6)
    status_msg = ft.Text("", size=13, color=theme.DANGER)
    offline_switch = ft.Switch(label=S.CREATE_RIDE_OFFLINE_TOGGLE, value=False)
    progress_bar = ft.ProgressBar(visible=False, color=theme.ACCENT)

    def build_planner_map() -> ft.Control:
        if not _HAS_MAP:
            return ft.Container(
                height=300,
                bgcolor=theme.SURFACE,
                alignment=ft.Alignment.CENTER,
                content=ft.Text("Map preview unavailable.", color=theme.TEXT_SECONDARY),
            )
        layers: list = [
            fmap.TileLayer(
                url_template=_settings.tile_url_template,
                subdomains=["a", "b", "c", "d"],
                user_agent_package_name="dev.ridemate.app",
            )
        ]
        route = calculated_route[0]
        if route is not None and route.polyline:
            layers.append(
                fmap.PolylineLayer(
                    polylines=[
                        fmap.PolylineMarker(
                            coordinates=[
                                fmap.MapLatitudeLongitude(lat, lng)
                                for lat, lng in route.polyline
                            ],
                            color=theme.ACCENT,
                            stroke_width=5.0,
                        )
                    ],
                )
            )
        markers: list = []
        if start_point[0] is not None:
            markers.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(
                        start_point[0].lat, start_point[0].lng
                    ),
                    content=ft.Container(
                        width=32, height=32, border_radius=theme.RADIUS_PILL,
                        bgcolor=theme.SUCCESS, alignment=ft.Alignment.CENTER,
                        content=ft.Text("A", color=theme.ON_ACCENT,
                                        weight=ft.FontWeight.BOLD),
                    ),
                )
            )
        if dest_point[0] is not None:
            markers.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(
                        dest_point[0].lat, dest_point[0].lng
                    ),
                    content=ft.Container(
                        width=32, height=32, border_radius=theme.RADIUS_PILL,
                        bgcolor=theme.DANGER, alignment=ft.Alignment.CENTER,
                        content=ft.Text("B", color=theme.ON_ACCENT,
                                        weight=ft.FontWeight.BOLD),
                    ),
                )
            )
        for st in accepted_stops:
            markers.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(st.lat, st.lng),
                    content=ft.Icon(icon=ft.Icons.LOCATION_ON,
                                    color=theme.ACCENT, size=24),
                )
            )
        if my_pos[0] is not None:
            markers.append(
                fmap.Marker(
                    coordinates=fmap.MapLatitudeLongitude(my_pos[0][0], my_pos[0][1]),
                    content=ft.Container(
                        width=24, height=24, border_radius=theme.RADIUS_PILL,
                        bgcolor=theme.ACCENT_CURRENT_USER,
                        border=ft.Border.all(3, theme.ON_ACCENT),
                    ),
                )
            )
        if markers:
            layers.append(fmap.MarkerLayer(markers=markers))
        center = fmap.MapLatitudeLongitude(12.9716, 77.5946)
        if start_point[0] is not None:
            center = fmap.MapLatitudeLongitude(start_point[0].lat, start_point[0].lng)
        elif my_pos[0] is not None:
            center = fmap.MapLatitudeLongitude(my_pos[0][0], my_pos[0][1])
        return fmap.Map(
            expand=True,
            initial_center=center,
            initial_zoom=13,
            layers=layers,
            on_tap=lambda e: page.run_task(on_map_tap, e),
        )

    map_holder = ft.Container(height=300, content=build_planner_map())

    def rebuild_map() -> None:
        map_holder.content = build_planner_map()
        page.update()

    async def on_map_tap(event) -> None:
        target = tap_target[0]
        if target is None:
            status_msg.value = "Tap 'Set Start' or 'Set Dest', then tap the map."
            page.update()
            return
        try:
            coords = event.coordinates
            lat, lng = float(coords.latitude), float(coords.longitude)
        except Exception:
            return
        wp = await geocoder.reverse(lat, lng)
        if target == "start":
            start_point[0] = wp
            start_search_input.value = wp.name
        else:
            dest_point[0] = wp
            dest_search_input.value = wp.name
        tap_target[0] = None
        refresh_tap_buttons()
        rebuild_map()
        await recalculate_route()

    async def use_my_location(_e: ft.ControlEvent) -> None:
        if geo is None:
            status_msg.value = (
                "Live GPS needs an Android build — on desktop, type a place "
                "or tap the map instead."
            )
            page.update()
            return
        status_msg.value = "Getting your location…"
        page.update()
        try:
            await geo.request_permission()
            pos = await geo.get_current_position()
            my_pos[0] = (float(pos.latitude), float(pos.longitude))
            wp = await geocoder.reverse(my_pos[0][0], my_pos[0][1])
            start_point[0] = wp
            start_search_input.value = f"My location ({wp.name})"
            status_msg.value = ""
            rebuild_map()
            await recalculate_route()
        except Exception as ex:
            status_msg.value = f"Location error: {ex}"
            page.update()

    async def do_search(query: str, is_start: bool) -> None:
        target_col = start_results_col if is_start else dest_results_col
        target_col.controls.clear()
        if len(query.strip()) < 2:
            target_col.visible = False
            page.update()
            return
        results = await geocoder.search(query, limit=4)
        if not results:
            target_col.visible = False
            page.update()
            return
        for wp in results:
            def on_select(_e, picked=wp, for_start=is_start):
                if for_start:
                    start_point[0] = picked
                    start_search_input.value = picked.name
                    start_results_col.visible = False
                else:
                    dest_point[0] = picked
                    dest_search_input.value = picked.name
                    dest_results_col.visible = False
                page.update()
                page.run_task(recalculate_route)

            target_col.controls.append(
                ft.ListTile(
                    title=ft.Text(wp.name, size=13, weight=ft.FontWeight.BOLD),
                    subtitle=ft.Text(wp.address, size=11, color=theme.TEXT_SECONDARY),
                    dense=True,
                    on_click=on_select,
                )
            )
        target_col.visible = True
        page.update()

    start_search_input.on_change = lambda e: page.run_task(do_search, e.control.value, True)
    dest_search_input.on_change = lambda e: page.run_task(do_search, e.control.value, False)

    async def recalculate_route() -> None:
        if not start_point[0] or not dest_point[0]:
            return
        progress_bar.visible = True
        status_msg.value = ""
        page.update()
        coords = [(start_point[0].lat, start_point[0].lng)]
        for s in accepted_stops:
            coords.append((s.lat, s.lng))
        coords.append((dest_point[0].lat, dest_point[0].lng))
        try:
            route = await router.calculate_route(coords, mode=mode[0])
            calculated_route[0] = route
            dist_km = route.distance_m / 1000.0
            dur_hr = route.duration_s / 3600.0
            summary_text.value = (
                f"{mode[0].capitalize()} • Distance: {dist_km:.1f} km"
                f" • Driving time: {dur_hr:.1f} hrs"
            )
            suggestions = await suggester.suggest_stops(route)
            suggested_stops.clear()
            suggested_stops.extend(suggestions)
            render_suggested_stops()
            rebuild_map()
        except Exception as ex:
            status_msg.value = f"Route error: {ex}"
        finally:
            progress_bar.visible = False
            page.update()

    def render_suggested_stops() -> None:
        suggested_stops_col.controls.clear()
        if not suggested_stops:
            return
        suggested_stops_col.controls.append(
            ft.Text(
                S.CREATE_RIDE_SUGGESTED_STOPS,
                size=13,
                weight=ft.FontWeight.BOLD,
                color=theme.ON_SURFACE_MUTED,
            )
        )
        for s in suggested_stops:
            def accept_stop(_e, stop=s):
                suggested_stops.remove(stop)
                accepted_stops.append(stop)
                render_accepted_stops()
                render_suggested_stops()
                page.run_task(recalculate_route)

            def dismiss_stop(_e, stop=s):
                suggested_stops.remove(stop)
                render_suggested_stops()
                page.update()

            suggested_stops_col.controls.append(
                ft.Container(
                    bgcolor=theme.SURFACE_ALT,
                    padding=theme.SPACING_SM,
                    border_radius=theme.RADIUS_CARD,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                controls=[
                                    ft.Text(s.name, size=13, weight=ft.FontWeight.W_500),
                                    ft.Text(
                                        f"{s.stop_type.capitalize()} • {s.planned_halt_min}m halt",
                                        size=11,
                                        color=theme.TEXT_SECONDARY,
                                    ),
                                ]
                            ),
                            ft.Row(
                                controls=[
                                    ft.IconButton(
                                        ft.Icons.CHECK,
                                        icon_color=theme.SUCCESS,
                                        tooltip="Add Stop",
                                        on_click=accept_stop,
                                    ),
                                    ft.IconButton(
                                        ft.Icons.CLOSE,
                                        icon_color=theme.ERROR,
                                        tooltip="Dismiss",
                                        on_click=dismiss_stop,
                                    ),
                                ]
                            ),
                        ],
                    ),
                )
            )
        page.update()

    def render_accepted_stops() -> None:
        stops_list_col.controls.clear()
        for idx, s in enumerate(accepted_stops):
            def remove_stop(_e, stop=s):
                accepted_stops.remove(stop)
                render_accepted_stops()
                page.run_task(recalculate_route)

            stops_list_col.controls.append(
                ft.Container(
                    bgcolor=theme.SURFACE,
                    padding=theme.SPACING_SM,
                    border_radius=theme.RADIUS_CARD,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(f"#{idx+1} {s.name} ({s.planned_halt_min}m)", size=13),
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                icon_color=theme.DANGER,
                                on_click=remove_stop,
                            ),
                        ],
                    ),
                )
            )
        page.update()

    tap_start_btn = ft.OutlinedButton("Tap: Set Start")
    tap_dest_btn = ft.OutlinedButton("Tap: Set Dest")

    def refresh_tap_buttons() -> None:
        # Flet 1.x buttons use content, not text.
        tap_start_btn.content = ft.Text(
            "✓ Start" if tap_target[0] == "start" else "Tap: Set Start"
        )
        tap_dest_btn.content = ft.Text(
            "✓ Dest" if tap_target[0] == "dest" else "Tap: Set Dest"
        )
        page.update()

    def arm_start(_e: ft.ControlEvent) -> None:
        tap_target[0] = None if tap_target[0] == "start" else "start"
        refresh_tap_buttons()

    def arm_dest(_e: ft.ControlEvent) -> None:
        tap_target[0] = None if tap_target[0] == "dest" else "dest"
        refresh_tap_buttons()

    tap_start_btn.on_click = arm_start
    tap_dest_btn.on_click = arm_dest

    mode_row = ft.Row(spacing=theme.SPACING_S)

    def refresh_mode_row() -> None:
        mode_row.controls.clear()
        for m in TRAVEL_MODES:
            def pick(_e, picked=m):
                mode[0] = picked
                refresh_mode_row()
                page.run_task(recalculate_route)

            if m == mode[0]:
                mode_row.controls.append(
                    ft.FilledButton(content=ft.Text(m.capitalize()), on_click=pick)
                )
            else:
                mode_row.controls.append(ft.OutlinedButton(m.capitalize(), on_click=pick))
        page.update()

    refresh_mode_row()

    async def resolve_point(text: str, picked: Waypoint | None) -> Waypoint | None:
        if picked is not None:
            return picked
        if text and len(text.strip()) >= 2:
            hits = await geocoder.search(text.strip(), limit=1)
            if hits:
                return hits[0]
        return None

    async def handle_create_ride(_e: ft.ControlEvent) -> None:
        start_point[0] = await resolve_point(start_search_input.value or "", start_point[0])
        dest_point[0] = await resolve_point(dest_search_input.value or "", dest_point[0])
        if start_point[0] and dest_point[0] and not calculated_route[0]:
            await recalculate_route()
        if not start_point[0] or not dest_point[0]:
            status_msg.value = (
                "Type a place and tap a suggestion, tap the map, or use your location."
            )
            page.update()
            return
        if not calculated_route[0]:
            status_msg.value = "Route not calculated yet."
            page.update()
            return
        uid = await auth.get_current_user_id()
        if not uid:
            go(page, "/auth")
            return
        progress_bar.visible = True
        status_msg.value = ""
        page.update()
        try:
            ride = await ride_svc.create_ride(
                host_id=uid,
                name=ride_name_input.value or "Group Ride",
                start=start_point[0],
                destination=dest_point[0],
                route=calculated_route[0],
                stops=accepted_stops,
                is_offline_ready=offline_switch.value,
            )
            progress_bar.visible = False
            go(page, f"/lobby?code={ride.join_code}&id={ride.id}&is_host=1")
        except Exception as ex:
            progress_bar.visible = False
            status_msg.value = str(ex)
            page.update()

    submit_btn = ft.FilledButton(
        content=ft.Text(S.CREATE_RIDE_SUBMIT),
        on_click=handle_create_ride,
        style=ft.ButtonStyle(
            bgcolor=theme.ACCENT,
            color=theme.ON_ACCENT,
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
        ),
    )

    return ft.View(
        route=_CREATE_RIDE_ROUTE,
        bgcolor=theme.BG,
        padding=theme.SPACING_MD,
        scroll=ft.ScrollMode.ADAPTIVE,
        appbar=ft.AppBar(
            title=ft.Text(S.CREATE_RIDE_TITLE, weight=ft.FontWeight.BOLD),
            bgcolor=theme.SURFACE,
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda _: go(page, "/home")),
        ),
        controls=[
            ride_name_input,
            ft.Text("Travel mode (route + ETA re-evaluated):",
                    size=13, weight=ft.FontWeight.BOLD),
            mode_row,
            map_holder,
            ft.Row(
                spacing=theme.SPACING_S,
                controls=[
                    primary_button("Use my location", use_my_location),
                    tap_start_btn,
                    tap_dest_btn,
                ],
            ),
            start_search_input,
            start_results_col,
            dest_search_input,
            dest_results_col,
            progress_bar,
            summary_text,
            ft.Divider(color=theme.SURFACE_BORDER),
            ft.Text("Planned Stops Along Route:", size=14, weight=ft.FontWeight.BOLD),
            stops_list_col,
            suggested_stops_col,
            offline_switch,
            status_msg,
            submit_btn,
            ft.Text(S.ABOUT_ATTRIBUTION, size=10, color=theme.TEXT_SECONDARY),
        ],
    )
