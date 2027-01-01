"""Ride lobby — created-code display (host) / waiting room (member)."""

from __future__ import annotations

import asyncio

import flet as ft

from app import strings, theme
from app.components import banner, member_chip, primary_button
from app.nav import go
from app.services.ride_service import RideService

S = strings.Strings
_ROUTE = "/lobby"
REFRESH_SECONDS = 5


def _query(page: ft.Page, key: str, default: str = "") -> str:
    try:
        uri = str(page.route or "")
        if "?" not in uri:
            return default
        qs = uri.split("?", 1)[1]
        for part in qs.split("&"):
            if "=" in part:
                k, _, v = part.partition("=")
                if k == key:
                    return v
        return default
    except Exception:
        return default


def lobby_view(page: ft.Page, ride_service: RideService | None = None) -> ft.View:
    svc = ride_service or RideService()
    code = _query(page, "code")
    ride_id = _query(page, "id")
    is_host = _query(page, "is_host") == "1"

    code_text = ft.Text(code or "------", size=48, weight=ft.FontWeight.BOLD,
                        color=theme.ACCENT, text_align=ft.TextAlign.CENTER,
                        selectable=True)
    members_col = ft.Column(spacing=theme.SPACING_S)
    status = ft.Text("", size=theme.FONT_SIZE_LABEL, color=theme.TEXT_SECONDARY)

    initial_route = page.route
    closed = False
    busy = False

    def current() -> bool:
        return not closed and page.route == initial_route

    async def refresh() -> None:
        nonlocal closed, busy
        if busy or not current() or not code:
            return
        busy = True
        try:
            ride, _stops, members = await asyncio.wait_for(svc.get_ride_by_code(code), 10)
            if not current():
                return
            if not ride.id or (ride_id and ride_id != ride.id):
                raise ValueError("This code no longer matches the ride. Return home.")
            members = [m for m in members if m.left_at is None]
            members_col.controls.clear()
            for m in members:
                members_col.controls.append(
                    member_chip(m.display_name, m.role, m.marker_color, online=m.is_online)
                )
            if not members:
                members_col.controls.append(ft.Text("No members yet.",
                                                   color=theme.TEXT_SECONDARY))
            status.value = f"{len(members)} rider(s) • status: {ride.status}"
            if ride.status == "active":
                closed = True
                go(page, f"/live?code={code}&id={ride.id}")
                return
            page.update()
        except Exception as ex:
            if current():
                status.value = str(ex) or "Lobby unavailable. Retrying…"
                page.update()
        finally:
            busy = False

    async def watch() -> None:
        while current() and code:
            if page.app_visible:
                await refresh()
            if current():
                await asyncio.sleep(REFRESH_SECONDS)

    async def copy_code(_e: ft.ControlEvent) -> None:
        # NOTE: ft.Clipboard is not recognized by the flet-desktop client
        # ("Unknown control"). The code text above is selectable, so desktop
        # users copy it manually; native clipboard returns with mobile builds.
        status.value = "Select the code above to copy it manually."
        page.update()

    async def start_ride(_e: ft.ControlEvent) -> None:
        from app.services.auth_service import AuthService

        uid = await AuthService().get_current_user_id()
        if not current() or not uid or not ride_id:
            return
        try:
            await svc.start_ride(ride_id, uid)
            await refresh()
        except Exception as ex:
            status.value = str(ex)
            page.update()

    monitor = page.run_task(watch)

    class LobbyView(ft.View):
        def will_unmount(self):
            nonlocal closed
            closed = True
            monitor.cancel()
            super().will_unmount()

    actions: list[ft.Control] = [
        primary_button(S.RIDE_COPY_CODE, copy_code),
    ]
    if is_host:
        actions.append(primary_button(S.RIDE_START_RIDE, start_ride))
    else:
        actions.append(banner(S.RIDE_WAITING_FOR_HOST))

    return LobbyView(
        route=_ROUTE,
        bgcolor=theme.BG,
        padding=theme.SPACING_M,
        scroll=ft.ScrollMode.ADAPTIVE,
        appbar=ft.AppBar(
            title=ft.Text(S.RIDE_CREATED_TITLE if is_host else S.JOIN_RIDE_TITLE,
                          weight=ft.FontWeight.BOLD),
            bgcolor=theme.SURFACE,
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda _: go(page, "/home")),
        ),
        controls=[
            ft.Text(S.RIDE_CODE_LABEL, color=theme.TEXT_SECONDARY,
                    text_align=ft.TextAlign.CENTER),
            code_text,
            ft.Text(f"{S.RIDE_MEMBERS_JOINED}:", weight=ft.FontWeight.BOLD),
            members_col,
            status,
            *actions,
            primary_button("Refresh", lambda _: page.run_task(refresh)),
        ],
    )
