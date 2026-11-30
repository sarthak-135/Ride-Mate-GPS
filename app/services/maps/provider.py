"""Abstract base class for map tile and metadata providers."""

from __future__ import annotations

from abc import ABC, abstractmethod


class MapProvider(ABC):
    """Abstraction decoupling views from specific tile/map providers."""

    @abstractmethod
    def get_tile_url_template(self) -> str:
        """Tile URL template with {z}/{x}/{y} placeholders."""

    @abstractmethod
    def get_attribution(self) -> str:
        """Attribution text required by provider terms."""
