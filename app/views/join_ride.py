"""Join Ride view — code entry, ride review, join, lobby-wait."""

from __future__ import annotations

import flet as ft

from app import strings, theme
from app.components import banner, primary_button, stop_card
from app.nav import go
from app.services.ride_service import RideEndedError, RideFullError, RideNotFoundError, RideService
from app.utils.formatters import (
    format_distance,
    format_duration,
    is_valid_join_code,
    normalize_join_code,
)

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
    join_btn = primary_button(S.JOIN_RIDE_CONFIRM, on_click=lambda _: page.run_task(do_join))
    join_btn.visible = False
    found: dict = {"ride": None}

    async def do_lookup(_e: ft.ControlEvent | None = None) -> None:
        code = normalize_join_code(code_input.value or "")
        review_col.controls.clear()
        review_col.visible = False
        join_btn.visible = False
        found["ride"] = None
        if not is_valid_join_code(code):
            status.value = S.JOIN_RIDE_NOT_FOUND
            page.update()
            return
        status.value = S.LOADING
        status.color = theme.TEXT_SECONDARY
        page.update()
        try:
            ride, stops, members = await svc.get_ride_by_code(code)
            found["ride"] = ride
            status.value = ""
            host_name = "Host"
            host_photo = None
            for m in members:
                if m.role == "host":
                    host_name = m.display_name
                    host_photo = m.avatar_url
                    break
            review_col.controls.extend(
                [
                    ft.Text(ride.name, size=theme.FONT_SIZE_TITLE, weight=ft.FontWeight.BOLD),
                    ft.Text(f"{S.JOIN_RIDE_HOST_BY}: {host_name}",
                            size=theme.FONT_SIZE_LABEL, color=theme.TEXT_SECONDARY),
                    banner(f"{ride.start_name} → {ride.dest_name}\n"
                           f"{format_distance(ride.total_distance_m)} • "
                           f"{format_duration(ride.est_duration_s)}"),
                    ft.Text(f"{S.JOIN_RIDE_STOPS} ({len(stops)})",
                            size=theme.FONT_SIZE_LABEL, weight=ft.FontWeight.BOLD),
                ]
            )
            for st in stops:
                review_col.controls.append(
                    stop_card(st.name, f"{st.stop_type} • {st.planned_halt_min} min halt")
                )
            review_col.controls.append(
                ft.Text(f"{len(members)}/{ride.max_members} riders joined • "
                        + ", ".join(m.display_name for m in members[:5]),
                        size=theme.FONT_SIZE_CAPTION, color=theme.TEXT_SECONDARY)
            )
            if host_photo:
                pass  # avatar URL shown on Live Ride markers; kept as data here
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

        ride = found["ride"]
        if ride is None:
            return
        uid = await AuthService().get_current_user_id()
        if not uid:
            go(page, "/auth")
            return
        try:
            await svc.join_ride(ride.join_code, uid)
            go(page, f"/lobby?code={ride.join_code}&id={ride.id}&is_host=0")
        except RideFullError:
            status.value = S.JOIN_RIDE_FULL
            status.color = theme.DANGER
            page.update()
        except Exception as ex:
            status.value = str(ex)
            status.color = theme.DANGER
            page.update()

    code_input.on_change = lambda e: (
        setattr(code_input, "value", normalize_join_code(e.control.value or "")),
        page.run_task(do_lookup) if len(normalize_join_code(e.control.value or "")) == 6 else None,
        page.update(),
    )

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
