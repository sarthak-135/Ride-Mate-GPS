"""App views module."""

from app.views.auth import auth_view
from app.views.create_ride import create_ride_view
from app.views.home import home_view
from app.views.join_ride import join_ride_view
from app.views.live_ride import live_ride_view
from app.views.lobby import lobby_view
from app.views.misc import about_view, donate_view, history_view, summary_view
from app.views.profile import profile_view
from app.views.splash import splash_view

__all__ = [
    "about_view",
    "auth_view",
    "create_ride_view",
    "donate_view",
    "history_view",
    "home_view",
    "join_ride_view",
    "live_ride_view",
    "lobby_view",
    "profile_view",
    "splash_view",
    "summary_view",
]
