"""Join Ride view — code entry, ride review, join, lobby-wait."""

from __future__ import annotations

import flet as ft

from app import strings, theme
from app.components import primary_button
from app.nav import go
from app.services.ride_service import RideEndedError, RideFullError, RideNotFoundError, RideService
from app.utils.formatters import is_valid_join_code, normalize_join_code

S = strings.Strings
_ROUTE = "/join_ride"


def join_ride_view(page: ft.Page, ride_service: RideService | None = None) -> ft.View:
    svc = ride_service or RideService()
    code_input = ft.TextField(
        label=S.JOIN_RIDE_CODE_HINT,
        max_length=6,
        capitalization=ft.TextCapitalization.CHARACTERS,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    status = ft.Text("", size=theme.FONT_SIZE_LABEL, color=theme.DANGER)
    review_col = ft.Column(spacing=theme.SPACING_S, visible=False)
    join_btn = primary_button(S.JOIN_RIDE_CONFIRM, on_click=lambda e: page.run_task(do_join, e))
    join_btn.visible = False
    found: dict = {"code": None}

    async def do_lookup(_e: ft.ControlEvent | None = None) -> None:
        code = normalize_join_code(code_input.value or "")
        review_col.controls.clear()
        review_col.visible = False
        join_btn.visible = False
        found["code"] = None
        if not is_valid_join_code(code):
            status.value = S.JOIN_RIDE_NOT_FOUND
            page.update()
            return
        status.value = S.LOADING
        status.color = theme.TEXT_SECONDARY
        page.update()
        try:
            name = await svc.preview_invite(code)
            if code != normalize_join_code(code_input.value or ""):
                return
            found["code"] = code
            status.value = ""
            review_col.controls.append(
                ft.Text(name, size=theme.FONT_SIZE_TITLE, weight=ft.FontWeight.BOLD)
            )
            review_col.visible = True
            join_btn.visible = True
        except RideNotFoundError:
            status.value = S.JOIN_RIDE_NOT_FOUND
            status.color = theme.DANGER
        except RideEndedError:
            status.value = S.JOIN_RIDE_ENDED
            status.color = theme.DANGER
        except Exception as ex:
            status.value = str(ex)
            status.color = theme.DANGER
        page.update()

    async def do_join(_e: ft.ControlEvent) -> None:
        from app.services.auth_service import AuthService

        code = found["code"]
        if not code or code != normalize_join_code(code_input.value or ""):
            return
        uid = await AuthService().get_current_user_id()
        if not uid:
            go(page, "/auth")
            return
        try:
            member = await svc.join_ride(code, uid)
            go(page, f"/lobby?code={code}&id={member.ride_id}&is_host=0")
        except RideFullError:
            status.value = S.JOIN_RIDE_FULL
            status.color = theme.DANGER
            page.update()
        except Exception as ex:
            status.value = str(ex)
            status.color = theme.DANGER
            page.update()

    def on_code_change(e):
        found["code"] = None
        review_col.visible = join_btn.visible = False
        code_input.value = normalize_join_code(e.control.value or "")
        status.value = ""
        page.update()

    code_input.on_change = on_code_change

    return ft.View(
        route=_ROUTE,
        bgcolor=theme.BG,
        padding=theme.SPACING_M,
        scroll=ft.ScrollMode.ADAPTIVE,
        appbar=ft.AppBar(
            title=ft.Text(S.JOIN_RIDE_TITLE, weight=ft.FontWeight.BOLD),
            bgcolor=theme.SURFACE,
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda _: go(page, "/home")),
        ),
        controls=[
            code_input,
            primary_button("Look up ride", do_lookup),
            status,
            review_col,
            join_btn,
        ],
    )
