"""Technical Spike: Android continuous GPS tracking with flet-geolocator.

Validates that:
1. Android location permissions can be requested via flet-permission-handler.
2. Continuous GPS position updates can be started via flet-geolocator.
3. Android Foreground Notification service can be configured so GPS fixes continue
   while backgrounded or with screen off.
4. Every fix is logged to the UI and appended to a local JSONL log file (spike_gps.jsonl).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import flet as ft
import flet_geolocator as fg
import flet_permission_handler as fph

LOG_FILE = Path(__file__).resolve().parent / "spike_gps.jsonl"


async def main(page: ft.Page) -> None:
    page.title = "RideMate — Location Spike"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 20

    ph = fph.PermissionHandler()
    geo = fg.Geolocator()
    page.overlay.extend([ph, geo])

    status_text = ft.Text("Initializing...", size=16, weight=ft.FontWeight.W_500)
    fix_count_text = ft.Text("Fixes received: 0", size=14)
    latest_fix_text = ft.Text("No GPS fixes yet.", size=12, color=ft.Colors.GREY_400)
    log_column = ft.ListView(expand=True, spacing=6, auto_scroll=True)

    fix_count = 0

    def append_log(entry: dict) -> None:
        nonlocal fix_count
        fix_count += 1
        fix_count_text.value = f"Fixes received: {fix_count}"
        latest_fix_text.value = (
            f"Lat: {entry['lat']:.5f}, Lng: {entry['lng']:.5f} | "
            f"Speed: {entry['speed']:.1f} m/s | Acc: {entry['accuracy']:.1f} m | "
            f"Time: {entry['ts']}"
        )
        log_column.controls.append(
            ft.Container(
                content=ft.Text(latest_fix_text.value, size=11, font_family="monospace"),
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                padding=6,
                border_radius=4,
            )
        )
        page.update()

        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError as ex:
            print(f"Error writing to {LOG_FILE}: {ex}")

    async def handle_position_change(e: fg.GeolocatorPositionChangeEvent) -> None:
        pos = e.position
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "lat": pos.latitude,
            "lng": pos.longitude,
            "speed": pos.speed or 0.0,
            "heading": pos.heading or 0.0,
            "accuracy": pos.accuracy or 0.0,
            "altitude": pos.altitude or 0.0,
        }
        append_log(entry)

    geo.on_position_change = handle_position_change

    async def start_tracking(_e: ft.ControlEvent | None = None) -> None:
        status_text.value = "Requesting location permissions..."
        page.update()

        perm_status = await ph.request_permission(fph.Permission.LOCATION)
        if perm_status not in (fph.PermissionStatus.GRANTED, fph.PermissionStatus.RESTRICTED):
            status_text.value = f"Location permission denied ({perm_status})"
            page.update()
            return

        status_text.value = "Configuring Android foreground service..."
        page.update()

        fg_config = fg.ForegroundNotificationConfiguration(
            notification_title="RideMate Tracking",
            notification_text="Recording group ride location fixes in the background",
            notification_channel_name="ridemate_location_channel",
            notification_enable_wake_lock=True,
            notification_enable_wifi_lock=False,
            notification_set_ongoing=True,
        )

        android_config = fg.GeolocatorAndroidConfiguration(
            accuracy=fg.GeolocatorPositionAccuracy.HIGH,
            interval_duration=5000,
            distance_filter=0,
            foreground_notification_config=fg_config,
        )

        status_text.value = "Active: Listening for GPS fixes..."
        page.update()

        await geo.start_listening(
            configuration=fg.GeolocatorConfiguration(
                android=android_config,
            )
        )

    async def stop_tracking(_e: ft.ControlEvent | None = None) -> None:
        await geo.stop_listening()
        status_text.value = "Stopped GPS tracking."
        page.update()

    start_btn = ft.FilledButton(
        "Start Tracking",
        on_click=start_tracking,
    )
    stop_btn = ft.OutlinedButton("Stop Tracking", on_click=stop_tracking)

    page.add(
        ft.Column(
            expand=True,
            controls=[
                ft.Text("RideMate — Location Spike", size=22, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Continuous GPS logging with Android Foreground Service",
                    size=13,
                    color=ft.Colors.GREY_400,
                ),
                ft.Divider(),
                status_text,
                fix_count_text,
                latest_fix_text,
                ft.Row([start_btn, stop_btn]),
                ft.Divider(),
                ft.Text(
                    "Live Fix Stream (written to spike_gps.jsonl):",
                    size=13,
                    weight=ft.FontWeight.W_500,
                ),
                log_column,
            ],
        )
    )

    page.update()


if __name__ == "__main__":
    ft.run(main)
