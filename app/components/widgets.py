"""Reusable widgets: buttons, cards, member chips, banners."""

from __future__ import annotations

import flet as ft

from app import strings, theme

S = strings.Strings


def primary_button(text: str, on_click, danger: bool = False) -> ft.FilledButton:
    return ft.FilledButton(
        content=ft.Text(text),
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor=theme.DANGER if danger else theme.ACCENT,
            color=theme.ON_ACCENT,
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
        ),
    )


def set_button_label(btn: ft.Button, text: str) -> None:
    """Flet 1.x buttons expose `content`, not `text` — update either form."""
    if isinstance(btn.content, ft.Text):
        btn.content.value = text
    else:
        btn.content = ft.Text(text)


def stop_card(
    name: str,
    subtitle: str,
    reached: bool = False,
) -> ft.Container:
    return ft.Container(
        bgcolor=theme.SURFACE,
        padding=theme.SPACING_M,
        border_radius=theme.RADIUS_CARD,
        content=ft.Row(
            spacing=theme.SPACING_S,
            controls=[
                ft.Icon(
                    icon=ft.Icons.CHECK_CIRCLE if reached else ft.Icons.LOCATION_ON,
                    color=theme.SUCCESS if reached else theme.ACCENT,
                ),
                ft.Column(
                    spacing=theme.SPACING_XS,
                    expand=True,
                    controls=[
                        ft.Text(name, size=theme.FONT_SIZE_BODY, weight=ft.FontWeight.W_500),
                        ft.Text(subtitle, size=theme.FONT_SIZE_LABEL, color=theme.TEXT_SECONDARY),
                    ],
                ),
            ],
        ),
    )


def member_chip(
    name: str,
    detail: str,
    color: str,
    online: bool = True,
) -> ft.Container:
    return ft.Container(
        bgcolor=theme.SURFACE,
        padding=theme.SPACING_S,
        border_radius=theme.RADIUS_PILL,
        content=ft.Row(
            spacing=theme.SPACING_S,
            controls=[
                ft.Container(
                    width=40,
                    height=40,
                    border_radius=theme.RADIUS_PILL,
                    bgcolor=color,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        name[:1].upper() if name else "?",
                        color=theme.ON_ACCENT,
                        weight=ft.FontWeight.BOLD,
                    ),
                ),
                ft.Column(
                    spacing=0,
                    controls=[
                        ft.Text(name, size=theme.FONT_SIZE_LABEL, weight=ft.FontWeight.BOLD),
                        ft.Text(
                            ("● " if online else "○ ") + detail,
                            size=theme.FONT_SIZE_CAPTION,
                            color=theme.SUCCESS if online else theme.OFFLINE,
                        ),
                    ],
                ),
            ],
        ),
    )


def banner(text: str, kind: str = "info") -> ft.Container:
    color = {
        "info": theme.ACCENT,
        "danger": theme.DANGER,
        "success": theme.SUCCESS,
        "offline": theme.OFFLINE,
    }.get(kind, theme.ACCENT)
    return ft.Container(
        bgcolor=theme.SURFACE,
        padding=theme.SPACING_M,
        border_radius=theme.RADIUS_CARD,
        border=ft.Border.all(1, color),
        content=ft.Text(text, size=theme.FONT_SIZE_LABEL, color=theme.ON_SURFACE),
    )
