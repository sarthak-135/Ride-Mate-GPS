"""Environment-driven settings via pydantic-settings.

No secrets in code — everything comes from the environment or a local `.env`
file (see `.env.example`). `.env` is gitignored and never committed.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (parent of app/) — .env lives here regardless of the
# process working directory (`flet run app/main.py` may run with CWD=app/).
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """All runtime configuration, loaded from environment / `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Offline mode (bypasses Supabase for demo/development)
    offline_mode: bool = False

    # Supabase project credentials (anon key only — never the service key).
    supabase_url: str = ""
    supabase_anon_key: str = ""

    # OpenRouteService API key (free tier). Empty means routing falls back to OSRM.
    ors_api_key: str = ""

    # Raster tile source. Esri World Street Map (free, no key, generous app
    # terms). Note the {z}/{y}/{x} order Esri requires. Previous defaults
    # (tile.openstreetmap.org, CARTO) both 403/API-key-block app traffic.
    tile_url_template: str = (
        "https://server.arcgisonline.com/ArcGIS/rest/services/"
        "World_Street_Map/MapServer/tile/{z}/{y}/{x}"
    )

    log_level: str = "INFO"


settings = Settings()
