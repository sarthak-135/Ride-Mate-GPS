"""Ride Summary, History, About, Donate, and Ride History detail."""

from __future__ import annotations

import flet as ft

from app import strings, theme
from app.components import banner, member_chip, primary_button, set_button_label, stop_card
from app.nav import go
from app.services.ride_service import RideService
from app.utils.formatters import format_distance, format_duration, format_speed_ms

S = strings.Strings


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


def _back_bar(page: ft.Page, title: str) -> ft.AppBar:
    return ft.AppBar(
        title=ft.Text(title, weight=ft.FontWeight.BOLD),
        bgcolor=theme.SURFACE,
        leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda _: go(page, "/home")),
    )


def summary_view(page: ft.Page) -> ft.View:
    ride_id = _query(page, "id")
    svc = RideService()
    title = ft.Text(S.SUMMARY_TITLE, size=theme.FONT_SIZE_TITLE, weight=ft.FontWeight.BOLD)
    body = ft.Column(spacing=theme.SPACING_S)
    body.controls.append(ft.Text(S.LOADING, color=theme.TEXT_SECONDARY))

    async def load() -> None:
        try:
            ride, stops, members = await svc.ended_summary(ride_id)
            body.controls.clear()
            body.controls.append(ft.Text(ride.name, size=theme.FONT_SIZE_HEADLINE,
                                         weight=ft.FontWeight.BOLD))
            body.controls.append(banner(
                f"{format_distance(ride.total_distance_m)} • "
                f"{format_duration(ride.est_duration_s)} • {ride.start_name} → {ride.dest_name}"))
            body.controls.append(ft.Text(S.SUMMARY_GROUP_STATS, weight=ft.FontWeight.BOLD))
            for st in stops:
                body.controls.append(
                    stop_card(st.name, f"{st.stop_type} • {st.planned_halt_min} min")
                )
            body.controls.append(ft.Text(f"{S.SUMMARY_MEMBERS}: {len(members)}",
                                          weight=ft.FontWeight.BOLD))
            for m in members:
                body.controls.append(member_chip(
                    m.display_name,
                    f"{format_distance(m.distance_covered_m)} • {format_speed_ms(m.avg_speed)}",
                    m.marker_color, online=m.is_online))
            body.controls.append(banner(S.SUMMARY_REWARDS_COMING_SOON))
            body.controls.append(primary_button("Back Home", lambda _: go(page, "/home")))
            page.update()
        except Exception as ex:
            body.controls.clear()
            body.controls.append(banner(str(ex), kind="danger"))
            page.update()

    page.run_task(load)
    return ft.View(route="/summary", bgcolor=theme.BG, padding=theme.SPACING_M,
                   appbar=_back_bar(page, S.SUMMARY_TITLE),
                   controls=[title, body], scroll=ft.ScrollMode.ADAPTIVE)


def history_view(page: ft.Page) -> ft.View:
    body = ft.Column(spacing=theme.SPACING_S)
    body.controls.append(ft.Text(S.LOADING, color=theme.TEXT_SECONDARY))
    status = ft.Text("", size=theme.FONT_SIZE_LABEL, color=theme.DANGER)

    async def load() -> None:
        from app.services.auth_service import AuthService
        from app.services.ride_service import RideService
        from app.services.supabase_client import get_supabase

        try:
            uid = await AuthService().get_current_user_id()
            if not uid:
                go(page, "/auth")
                return
            svc = RideService()
            supabase = await get_supabase()
            res = (await supabase.table("ride_members").select("ride_id, rides(*)")
                   .eq("user_id", uid).execute())
            body.controls.clear()
            body.controls.append(status)
            rows = res.data or []
            if not rows:
                body.controls.append(ft.Text("No past rides yet.", color=theme.TEXT_SECONDARY))
            for row in rows:
                r = row.get("rides") or {}
                ride_id = str(r.get("id", ""))
                ride_status = str(r.get("status", ""))
                is_host = r.get("host_id") == uid
                action_label = "Delete" if is_host else "Leave"

                def make_remove(rid: str, host: bool, btn: ft.FilledButton, label: str):
                    armed = {"yes": False}

                    async def _remove(_e: ft.ControlEvent) -> None:
                        if not armed["yes"]:
                            armed["yes"] = True
                            set_button_label(btn, "Tap again to confirm")
                            page.update()
                            return
                        btn.disabled = True
                        status.value = "Working…"
                        page.update()
                        try:
                            if host:
                                await svc.delete_ride(rid, uid)
                            else:
                                await svc.leave_ride(rid, uid)
                            status.value = ""
                            await load()
                        except Exception as ex:
                            status.value = f"Failed: {ex}"
                            set_button_label(btn, label)
                            armed["yes"] = False
                            btn.disabled = False
                            page.update()
                    return _remove

                def make_end(rid: str):
                    async def _end(_e: ft.ControlEvent) -> None:
                        status.value = "Ending ride…"
                        page.update()
                        try:
                            await svc.end_ride(rid, uid)
                            status.value = ""
                            await load()
                        except Exception as ex:
                            status.value = f"Failed: {ex}"
                            page.update()
                    return _end

                remove_btn = primary_button(action_label, on_click=lambda _: None,
                                            danger=True)
                remove_btn.on_click = make_remove(ride_id, is_host, remove_btn, action_label)
                buttons: list[ft.Control] = [remove_btn]
                if is_host and ride_status in ("draft", "active"):
                    end_btn = primary_button("End ride", on_click=lambda _: None)
                    end_btn.on_click = make_end(ride_id)
                    buttons.append(end_btn)
                body.controls.append(
                    ft.Container(
                        bgcolor=theme.SURFACE,
                        padding=theme.SPACING_M,
                        border_radius=theme.RADIUS_CARD,
                        content=ft.Column(
                            spacing=theme.SPACING_S,
                            controls=[
                                ft.Text(str(r.get("name", "Ride")),
                                        size=theme.FONT_SIZE_BODY,
                                        weight=ft.FontWeight.BOLD),
                                ft.Text(
                                    f"{format_distance(float(r.get('total_distance_m') or 0))}"
                                    f" • {ride_status}"
                                    f" • {str(r.get('created_at', ''))[:10]}",
                                    size=theme.FONT_SIZE_LABEL,
                                    color=theme.TEXT_SECONDARY,
                                ),
                                ft.Row(
                                    spacing=theme.SPACING_S,
                                    controls=buttons,
                                ),
                            ],
                        ),
                    )
                )
            page.update()
        except Exception as ex:
            body.controls.clear()
            body.controls.append(banner(str(ex), kind="danger"))
            page.update()

    page.run_task(load)
    return ft.View(route="/history", bgcolor=theme.BG, padding=theme.SPACING_M,
                   appbar=_back_bar(page, S.DRAWER_RIDE_HISTORY),
                   controls=[body], scroll=ft.ScrollMode.ADAPTIVE)


def about_view(page: ft.Page) -> ft.View:
    return ft.View(
        route="/about", bgcolor=theme.BG, padding=theme.SPACING_M,
        appbar=_back_bar(page, S.ABOUT_TITLE),
        controls=[
            ft.Icon(icon=ft.Icons.TWO_WHEELER, size=64, color=theme.ACCENT),
            ft.Text(S.APP_NAME, size=theme.FONT_SIZE_HEADLINE, weight=ft.FontWeight.BOLD),
            ft.Text(S.ABOUT_TAGLINE, color=theme.TEXT_SECONDARY),
            ft.Text(S.ABOUT_AUTHOR, color=theme.TEXT_SECONDARY),
            ft.Text(S.ABOUT_VERSION, color=theme.TEXT_SECONDARY),
            banner(S.ABOUT_ATTRIBUTION),
        ],
    )


def donate_view(page: ft.Page) -> ft.View:
    return ft.View(
        route="/donate", bgcolor=theme.BG, padding=theme.SPACING_M,
        appbar=_back_bar(page, S.DONATE_TITLE),
        controls=[
            ft.Text(S.DONATE_TITLE, size=theme.FONT_SIZE_TITLE, weight=ft.FontWeight.BOLD),
            ft.Text(S.DONATE_DESC, color=theme.TEXT_SECONDARY),
            banner("UPI ID: ridemate@upi (placeholder)"),
        ],
    )
