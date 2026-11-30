"""Tests for AuthService and Profile model."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.profile import Profile
from app.services.auth_service import AuthError, AuthService
from app.services.supabase_client import reset_supabase_client, set_supabase_client


class TestProfileModel:
    def test_from_dict_defaults(self):
        data = {"id": "user-123"}
        p = Profile.from_dict(data)
        assert p.id == "user-123"
        assert p.display_name == "Rider"
        assert p.vehicle_type == "bike"
        assert p.total_rides == 0
        assert p.total_distance_m == 0.0

    def test_to_dict_roundtrip(self):
        p = Profile(
            id="u1",
            display_name="Alex",
            avatar_url="https://example.com/avatar.png",
            vehicle_type="car",
            vehicle_name="Thar 4x4",
            total_rides=5,
            total_distance_m=125000.5,
        )
        d = p.to_dict()
        assert d["id"] == "u1"
        assert d["display_name"] == "Alex"
        assert d["vehicle_type"] == "car"
        assert d["vehicle_name"] == "Thar 4x4"


class TestAuthService:
    @pytest.fixture(autouse=True)
    def clean_client(self):
        reset_supabase_client()
        yield
        reset_supabase_client()

    @pytest.mark.asyncio
    async def test_sign_up_success(self):
        mock_client = MagicMock()
        mock_user = MagicMock()
        mock_user.id = "test-uid-1"

        mock_auth_res = MagicMock()
        mock_auth_res.user = mock_user

        mock_client.auth.sign_up = AsyncMock(return_value=mock_auth_res)

        mock_table = MagicMock()
        mock_upsert = MagicMock()
        mock_execute = AsyncMock(return_value=MagicMock(data=[{}]))
        mock_table.upsert.return_value = mock_upsert
        mock_upsert.execute = mock_execute
        mock_client.table.return_value = mock_table

        set_supabase_client(mock_client)

        service = AuthService()
        profile = await service.sign_up(
            email="rider@example.com",
            password="secretpassword",
            display_name="Speedy",
            vehicle_type="bike",
            vehicle_name="Duke 390",
        )

        assert profile.id == "test-uid-1"
        assert profile.display_name == "Speedy"
        assert profile.vehicle_type == "bike"
        assert profile.vehicle_name == "Duke 390"

    @pytest.mark.asyncio
    async def test_sign_up_failure_raises_autherror(self):
        mock_client = MagicMock()
        mock_client.auth.sign_up = AsyncMock(side_effect=Exception("Database error"))
        set_supabase_client(mock_client)

        service = AuthService()
        with pytest.raises(AuthError):
            await service.sign_up(
                email="fail@example.com",
                password="pass",
                display_name="Fail",
            )
