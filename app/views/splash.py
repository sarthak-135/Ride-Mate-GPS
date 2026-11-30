"""Splash screen — centered RideMate logo + name, ~1.5s, nothing else.

Session check + routing decision (Home vs Auth) is added by the auth slice.
"""

import flet as ft

from app import strings, theme

_SPLASH_VIEW_ROUTE = "/splash"


def splash_view(page: ft.Page) -> ft.View:
    """Returns the splash ft.View. The 1.5s timer + navigation lives in main.py."""
    del page  # navigation is owned by main.py; kept in signature for symmetry

    return ft.View(
        route=_SPLASH_VIEW_ROUTE,
        bgcolor=theme.BG,
        vertical_alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            # TODO(branding): replace with the real logo asset when designed.
            ft.Icon(icon=ft.Icons.TWO_WHEELER, size=96, color=theme.ACCENT),
            ft.Text(
                strings.Strings.APP_NAME,
                size=theme.FONT_SIZE_DISPLAY,
                weight=ft.FontWeight.BOLD,
                color=theme.ON_SURFACE,
            ),
        ],
    )
