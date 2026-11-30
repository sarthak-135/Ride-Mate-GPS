"""OpenStreetMap tile provider implementation."""

from __future__ import annotations

from app.config import settings
from app.services.maps.provider import MapProvider


class OSMProvider(MapProvider):
    """OpenStreetMap tile provider using configured tile URL template."""

    def get_tile_url_template(self) -> str:
        return settings.tile_url_template

    def get_attribution(self) -> str:
        return "Powered by Esri | © OpenStreetMap contributors"
