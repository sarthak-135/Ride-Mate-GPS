"""Async Supabase client singleton wrapper."""

from __future__ import annotations

from typing import Any

from supabase import AsyncClient, create_async_client

from app.config import settings

_client: AsyncClient | None = None


async def get_supabase() -> AsyncClient:
    """Retrieve or initialize the async Supabase client."""
    global _client
    if _client is None:
        url = settings.supabase_url or "https://placeholder.supabase.co"
        key = settings.supabase_anon_key or "placeholder-key"
        _client = await create_async_client(url, key)
    return _client


def set_supabase_client(client: Any) -> None:
    """Inject a mock client for testing."""
    global _client
    _client = client


def reset_supabase_client() -> None:
    """Reset the client instance."""
    global _client
    _client = None
