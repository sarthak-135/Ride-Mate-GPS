"""Navigation helper — sync wrapper around async `Page.push_route`.

Flet 1.x made `push_route` a coroutine. Views call `go(page, route)` from
both sync callbacks (buttons, drawer) and async handlers; it schedules the
navigation via `run_task` so callers never need to await.
"""

from __future__ import annotations

import flet as ft


def go(page: ft.Page, route: str) -> None:
    page.run_task(page.push_route, route)
