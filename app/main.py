"""Flet entry point — route-based navigation and session bootstrap."""

import asyncio

import flet as ft

from app import strings, theme
from app.views import (
    about_view,
    auth_view,
    create_ride_view,
    donate_view,
    history_view,
    home_view,
    join_ride_view,
    live_ride_view,
    lobby_view,
    profile_view,
    splash_view,
    summary_view,
)

SPLASH_DURATION_S = 1.5

ROUTE_SPLASH = "/splash"
ROUTE_AUTH = "/auth"
ROUTE_HOME = "/home"
ROUTE_CREATE = "/create_ride"
ROUTE_JOIN = "/join_ride"
ROUTE_LOBBY = "/lobby"
ROUTE_LIVE = "/live"
ROUTE_SUMMARY = "/summary"
ROUTE_PROFILE = "/profile"
ROUTE_HISTORY = "/history"
ROUTE_ABOUT = "/about"
ROUTE_DONATE = "/donate"


def _build_theme() -> ft.Theme:
    """Dark-first theme from app/theme.py tokens."""
    return ft.Theme(
        color_scheme=ft.ColorScheme(
            primary=theme.ACCENT,
            on_primary=theme.ON_ACCENT,
            secondary=theme.ACCENT_CURRENT_USER,
            surface=theme.BG,
            error=theme.DANGER,
        ),
        visual_density=ft.VisualDensity.COMFORTABLE,
    )


def _set_theme(page: ft.Page) -> None:
    page.title = strings.Strings.APP_NAME
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = theme.BG
    page.theme = _build_theme()


def _base(route: str) -> str:
    return route.split("?", 1)[0]


def _build_router(page: ft.Page):
    def route_change(_: ft.RouteChangeEvent | None = None) -> None:
        base = _base(page.route or ROUTE_SPLASH)
        page.views.clear()
        if base == ROUTE_AUTH:
            page.views.append(auth_view(page))
        elif base == ROUTE_HOME:
            page.views.append(home_view(page))
        elif base == ROUTE_CREATE:
            page.views.append(create_ride_view(page))
        elif base == ROUTE_JOIN:
            page.views.append(join_ride_view(page))
        elif base == ROUTE_LOBBY:
            page.views.append(lobby_view(page))
        elif base == ROUTE_LIVE:
            page.views.append(live_ride_view(page))
        elif base == ROUTE_SUMMARY:
            page.views.append(summary_view(page))
        elif base == ROUTE_PROFILE:
            page.views.append(profile_view(page))
        elif base == ROUTE_HISTORY:
            page.views.append(history_view(page))
        elif base == ROUTE_ABOUT:
            page.views.append(about_view(page))
        elif base == ROUTE_DONATE:
            page.views.append(donate_view(page))
        else:
            page.views.append(splash_view(page))
        page.update()

    return route_change


async def _leave_splash(page: ft.Page) -> None:
    """Splash delay, then real session check: Home if logged in, else Auth."""
    await asyncio.sleep(SPLASH_DURATION_S)
    try:
        from app.config import settings

        # In offline mode, skip auth and go straight to home
        if settings.offline_mode:
            await page.push_route(ROUTE_HOME)
            return

        from app.services.auth_service import AuthService

        uid = await AuthService().get_current_user_id()
        await page.push_route(ROUTE_HOME if uid else ROUTE_AUTH)
    except Exception:
        await page.push_route(ROUTE_HOME)


def main(page: ft.Page) -> None:
    _set_theme(page)
    route_change = _build_router(page)
    page.on_route_change = route_change
    route_change()
    page.run_task(_leave_splash, page)


if __name__ == "__main__":
    ft.run(main)
