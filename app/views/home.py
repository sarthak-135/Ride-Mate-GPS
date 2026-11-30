"""Home screen — top bar, Create/Join cards, and the navigation drawer.

Slice 0: the top bar and drawer are real and working; drawer items are
non-functional placeholders (the drawer's Log Out navigates to Auth purely so
every route is reachable for navigation testing). The active-ride banner
appears once ride state exists.
"""

import flet as ft

from app import strings, theme
from app.nav import go

# Route constants duplicated from app.main to avoid a circular import
# (app.main imports this view module). Keep in sync with main.py.
ROUTE_AUTH = "/auth"

_HOME_VIEW_ROUTE = "/home"

# Drawer item order per spec section 5.
_DRAWER_CREATE = 0
_DRAWER_JOIN = 1
_DRAWER_HISTORY = 2
_DRAWER_ABOUT = 3
_DRAWER_DONATE = 4
_DRAWER_LOG_OUT = 5


def _nav_card(icon_name: str, title: str, subtitle: str, on_click) -> ft.Card:
    """A large, glove-friendly home card (min 48dp target, generous spacing)."""
    return ft.Card(
        bgcolor=theme.SURFACE,
        content=ft.Container(
            padding=theme.SPACING_L,
            on_click=on_click,
            content=ft.Row(
                spacing=theme.SPACING_M,
                controls=[
                    ft.Icon(icon=icon_name, size=36, color=theme.ACCENT),
                    ft.Column(
                        spacing=theme.SPACING_XS,
                        controls=[
                            ft.Text(
                                title,
                                size=theme.FONT_SIZE_TITLE,
                                weight=ft.FontWeight.BOLD,
                                color=theme.ON_SURFACE,
                            ),
                            ft.Text(
                                subtitle,
                                size=theme.FONT_SIZE_LABEL,
                                color=theme.TEXT_SECONDARY,
                            ),
                        ],
                    ),
                ],
            ),
        ),
    )


def _build_drawer(page: ft.Page) -> ft.NavigationDrawer:
    s = strings.Strings

    async def drawer_change(event: ft.ControlEvent) -> None:
        await page.close_drawer()
        idx = event.control.selected_index
        if idx == _DRAWER_LOG_OUT:
            go(page, ROUTE_AUTH)
        elif idx == _DRAWER_CREATE:
            go(page, "/create_ride")
        elif idx == _DRAWER_JOIN:
            go(page, "/join_ride")
        elif idx == _DRAWER_HISTORY:
            go(page, "/history")
        elif idx == _DRAWER_ABOUT:
            go(page, "/about")
        elif idx == _DRAWER_DONATE:
            go(page, "/donate")

    return ft.NavigationDrawer(
        on_change=drawer_change,
        controls=[
            ft.Container(
                padding=theme.SPACING_L,
                content=ft.Text(
                    s.APP_NAME,
                    size=theme.FONT_SIZE_TITLE,
                    weight=ft.FontWeight.BOLD,
                    color=theme.ON_SURFACE,
                ),
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.ADD_ROAD,
                label=s.DRAWER_CREATE_RIDE,
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.GROUP_ADD,
                label=s.DRAWER_JOIN_RIDE,
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.HISTORY,
                label=s.DRAWER_RIDE_HISTORY,
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.INFO_OUTLINE,
                label=s.DRAWER_ABOUT,
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.VOLUNTEER_ACTIVISM,
                label=s.DRAWER_DONATE,
            ),
            ft.NavigationDrawerDestination(
                icon=ft.Icons.LOGOUT,
                label=s.DRAWER_LOG_OUT,
            ),
        ],
    )


def _build_app_bar(page: ft.Page) -> ft.AppBar:
    s = strings.Strings
    return ft.AppBar(
        leading=ft.IconButton(
            icon=ft.Icons.MENU,
            tooltip=s.APP_NAME,
            on_click=lambda _e: page.run_task(page.show_drawer),
        ),
        title=ft.Text(
            s.APP_NAME,
            size=theme.FONT_SIZE_TITLE,
            weight=ft.FontWeight.BOLD,
            color=theme.ON_SURFACE,
        ),
        center_title=True,
        bgcolor=theme.BG,
        actions=[
            # TODO(profile): bind to the signed-in user's avatar + photo.
            ft.CircleAvatar(
                content=ft.Icon(icon=ft.Icons.PERSON),
                bgcolor=theme.SURFACE_ALT,
                color=theme.TEXT_SECONDARY,
            ),
        ],
    )


def home_view(page: ft.Page) -> ft.View:
    from app.components import banner as banner_widget

    s = strings.Strings

    # Active ride banner: hidden until ride state exists (slice: ride lifecycle).
    cards: list[ft.Control] = [
        _nav_card(
            ft.Icons.ADD_ROAD,
            s.HOME_CREATE_RIDE,
            s.HOME_CREATE_RIDE_DESC,
            lambda _e: go(page, "/create_ride"),
        ),
        _nav_card(
            ft.Icons.GROUP_ADD,
            s.HOME_JOIN_RIDE,
            s.HOME_JOIN_RIDE_DESC,
            lambda _e: go(page, "/join_ride"),
        ),
    ]
    body_col = ft.Column(spacing=theme.SPACING_L, width=360, controls=cards)

    async def refresh_open_ride() -> None:
        try:
            from app.services.auth_service import AuthService
            from app.services.ride_service import RideService

            uid = await AuthService().get_current_user_id()
            if not uid:
                return
            ride = await RideService().get_my_open_ride(uid)
            if ride is None:
                return
            is_host = ride.host_id == uid
            dest = (
                f"/lobby?code={ride.join_code}&id={ride.id}"
                f"&is_host={1 if is_host else 0}"
                if ride.status == "draft"
                else f"/live?code={ride.join_code}&id={ride.id}"
            )
            body_col.controls.append(
                ft.Container(
                    on_click=lambda _e: go(page, dest),
                    content=banner_widget(
                        f"{s.HOME_ACTIVE_RIDE_BANNER}\n{ride.name} • {ride.join_code}"
                    ),
                )
            )
            page.update()
        except Exception:
            pass

    page.run_task(refresh_open_ride)

    return ft.View(
        route=_HOME_VIEW_ROUTE,
        bgcolor=theme.BG,
        appbar=_build_app_bar(page),
        drawer=_build_drawer(page),
        vertical_alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[body_col],
    )
