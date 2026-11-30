"""Profile view — view & edit rider profile, vehicle info, and stats."""

from __future__ import annotations

import flet as ft

from app import strings, theme
from app.nav import go
from app.services.auth_service import AuthService

_PROFILE_ROUTE = "/profile"


def profile_view(page: ft.Page, auth_service: AuthService | None = None) -> ft.View:
    auth = auth_service or AuthService()

    display_name_input = ft.TextField(
        label=strings.Strings.PROFILE_DISPLAY_NAME,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    vehicle_type_dropdown = ft.Dropdown(
        label=strings.Strings.PROFILE_VEHICLE_TYPE,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
        options=[
            ft.dropdown.Option("bike", strings.Strings.AUTH_VEHICLE_TYPE_BIKE),
            ft.dropdown.Option("car", strings.Strings.AUTH_VEHICLE_TYPE_CAR),
        ],
        value="bike",
    )
    vehicle_name_input = ft.TextField(
        label=strings.Strings.PROFILE_VEHICLE_NAME,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )

    stats_rides = ft.Text("0", size=24, weight=ft.FontWeight.BOLD, color=theme.ACCENT)
    stats_dist = ft.Text("0.0 km", size=24, weight=ft.FontWeight.BOLD, color=theme.ACCENT)
    status_msg = ft.Text("", size=14, color=theme.SUCCESS)

    user_id_ref = [""]

    async def load_profile() -> None:
        uid = await auth.get_current_user_id()
        if not uid:
            go(page, "/auth")
            return
        user_id_ref[0] = uid
        profile = await auth.get_profile(uid)
        display_name_input.value = profile.display_name
        vehicle_type_dropdown.value = profile.vehicle_type
        vehicle_name_input.value = profile.vehicle_name or ""
        stats_rides.value = str(profile.total_rides)
        stats_dist.value = f"{profile.total_distance_m / 1000.0:.1f} km"
        page.update()

    async def save_profile(_e: ft.ControlEvent) -> None:
        if not user_id_ref[0]:
            return
        status_msg.value = strings.Strings.LOADING
        status_msg.color = theme.ACCENT
        page.update()

        try:
            await auth.update_profile(
                user_id=user_id_ref[0],
                display_name=display_name_input.value,
                vehicle_type=vehicle_type_dropdown.value,
                vehicle_name=vehicle_name_input.value,
            )
            status_msg.value = strings.Strings.PROFILE_SAVED
            status_msg.color = theme.SUCCESS
        except Exception as ex:
            status_msg.value = str(ex)
            status_msg.color = theme.ERROR
        page.update()

    async def handle_logout(_e: ft.ControlEvent) -> None:
        await auth.sign_out()
        go(page, "/auth")

    # Initial async load trigger
    page.run_task(load_profile)

    return ft.View(
        route=_PROFILE_ROUTE,
        bgcolor=theme.BG,
        padding=theme.SPACING_MD,
        appbar=ft.AppBar(
            title=ft.Text(strings.Strings.PROFILE_TITLE, weight=ft.FontWeight.BOLD),
            bgcolor=theme.SURFACE,
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda _: go(page, "/home")),
        ),
        controls=[
            ft.Container(
                bgcolor=theme.SURFACE,
                padding=theme.SPACING_MD,
                border_radius=theme.RADIUS_CARD,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_AROUND,
                    controls=[
                        ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    strings.Strings.PROFILE_TOTAL_RIDES,
                                    size=theme.FONT_SIZE_CAPTION,
                                    color=theme.ON_SURFACE_MUTED,
                                ),
                                stats_rides,
                            ],
                        ),
                        ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    strings.Strings.PROFILE_TOTAL_DISTANCE,
                                    size=theme.FONT_SIZE_CAPTION,
                                    color=theme.ON_SURFACE_MUTED,
                                ),
                                stats_dist,
                            ],
                        ),
                    ],
                ),
            ),
            ft.Container(height=theme.SPACING_SM),
            display_name_input,
            vehicle_type_dropdown,
            vehicle_name_input,
            status_msg,
            ft.FilledButton(
                strings.Strings.PROFILE_SAVE,
                on_click=save_profile,
                style=ft.ButtonStyle(
                    bgcolor=theme.ACCENT,
                    color=theme.ON_ACCENT,
                    shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
                ),
            ),
            ft.OutlinedButton(
                strings.Strings.DRAWER_LOG_OUT,
                on_click=handle_logout,
                style=ft.ButtonStyle(
                    color=theme.ERROR,
                    shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
                ),
            ),
        ],
    )
