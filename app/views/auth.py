"""Auth view — Email & password sign-up and login with Supabase."""

from __future__ import annotations

import flet as ft

from app import strings, theme
from app.components import set_button_label
from app.nav import go
from app.services.auth_service import AuthService

_AUTH_VIEW_ROUTE = "/auth"


def auth_view(page: ft.Page, auth_service: AuthService | None = None) -> ft.View:
    auth = auth_service or AuthService()

    is_sign_up = [False]  # Start on Log In by default

    email_input = ft.TextField(
        label=strings.Strings.AUTH_EMAIL,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
        autofocus=True,
    )
    password_input = ft.TextField(
        label=strings.Strings.AUTH_PASSWORD,
        password=True,
        can_reveal_password=True,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
    )
    name_input = ft.TextField(
        label=strings.Strings.AUTH_DISPLAY_NAME,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
        visible=False,
    )
    vehicle_type_dropdown = ft.Dropdown(
        label=strings.Strings.PROFILE_VEHICLE_TYPE,
        bgcolor=theme.SURFACE,
        border_radius=theme.RADIUS_INPUT,
        visible=False,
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
        visible=False,
    )

    error_text = ft.Text("", color=theme.ERROR, size=13, visible=False)
    progress_bar = ft.ProgressBar(visible=False, color=theme.ACCENT)

    submit_btn = ft.FilledButton(
        strings.Strings.AUTH_LOG_IN,
        style=ft.ButtonStyle(
            bgcolor=theme.ACCENT,
            color=theme.ON_ACCENT,
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
        ),
    )

    toggle_btn = ft.TextButton(
        strings.Strings.AUTH_NO_ACCOUNT_YET + " " + strings.Strings.AUTH_SIGN_UP,
    )

    def set_loading(loading: bool) -> None:
        progress_bar.visible = loading
        submit_btn.disabled = loading
        toggle_btn.disabled = loading
        page.update()

    def show_error(msg: str) -> None:
        error_text.value = msg
        error_text.visible = bool(msg)
        page.update()

    def toggle_mode(_e: ft.ControlEvent) -> None:
        is_sign_up[0] = not is_sign_up[0]
        name_input.visible = is_sign_up[0]
        vehicle_type_dropdown.visible = is_sign_up[0]
        vehicle_name_input.visible = is_sign_up[0]

        if is_sign_up[0]:
            set_button_label(submit_btn, strings.Strings.AUTH_SIGN_UP)
            set_button_label(
                toggle_btn,
                strings.Strings.AUTH_ALREADY_HAVE_ACCOUNT + " " + strings.Strings.AUTH_LOG_IN,
            )
        else:
            set_button_label(submit_btn, strings.Strings.AUTH_LOG_IN)
            set_button_label(
                toggle_btn,
                strings.Strings.AUTH_NO_ACCOUNT_YET + " " + strings.Strings.AUTH_SIGN_UP,
            )

        show_error("")
        page.update()

    toggle_btn.on_click = toggle_mode

    async def handle_submit(_e: ft.ControlEvent) -> None:
        show_error("")
        email = (email_input.value or "").strip()
        pwd = (password_input.value or "").strip()

        if not email or "@" not in email:
            show_error("Please enter a valid email address.")
            return
        if not pwd or len(pwd) < 6:
            show_error("Password must be at least 6 characters.")
            return

        set_loading(True)
        try:
            if is_sign_up[0]:
                display_name = (name_input.value or "").strip() or "Rider"
                v_type = vehicle_type_dropdown.value or "bike"
                v_name = (vehicle_name_input.value or "").strip() or None
                await auth.sign_up(
                    email=email,
                    password=pwd,
                    display_name=display_name,
                    vehicle_type=v_type,
                    vehicle_name=v_name,
                )
            else:
                await auth.sign_in(email=email, password=pwd)

            set_loading(False)
            go(page, "/home")
        except Exception as ex:
            set_loading(False)
            show_error(str(ex))

    submit_btn.on_click = handle_submit

    async def handle_google(_e: ft.ControlEvent) -> None:
        # NOTE: ft.UrlLauncher is not recognized by the flet-desktop client
        # ("Unknown control"), so Google OAuth is email-link only for now:
        # we fetch the provider URL and show it — full browser handoff
        # returns when UrlLauncher ships on desktop (mobile works via
        # system browser). Do not re-add UrlLauncher to page.overlay.
        try:
            url = await auth.sign_in_with_google()
            show_error(f"Open this URL to continue with Google:\n{url}")
        except Exception as ex:
            show_error(f"Google sign-in error: {ex}")

    google_btn = ft.OutlinedButton(
        strings.Strings.AUTH_CONTINUE_WITH_GOOGLE,
        icon=ft.Icons.G_TRANSLATE,
        on_click=handle_google,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=theme.RADIUS_BUTTON),
        ),
    )

    return ft.View(
        route=_AUTH_VIEW_ROUTE,
        bgcolor=theme.BG,
        vertical_alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        padding=theme.SPACING_LG,
        controls=[
            ft.Icon(icon=ft.Icons.TWO_WHEELER, size=64, color=theme.ACCENT),
            ft.Text(
                strings.Strings.APP_NAME,
                size=theme.FONT_SIZE_HEADLINE,
                weight=ft.FontWeight.BOLD,
                color=theme.ON_SURFACE,
            ),
            ft.Text(
                strings.Strings.SPLASH_TAGLINE,
                size=theme.FONT_SIZE_BODY,
                color=theme.ON_SURFACE_MUTED,
            ),
            ft.Container(height=theme.SPACING_MD),
            name_input,
            vehicle_type_dropdown,
            vehicle_name_input,
            email_input,
            password_input,
            error_text,
            progress_bar,
            ft.Container(height=theme.SPACING_SM),
            submit_btn,
            toggle_btn,
            ft.Divider(height=theme.SPACING_MD, color=theme.SURFACE_BORDER),
            google_btn,
        ],
    )
