"""Authentication and profile management service."""

from __future__ import annotations

import logging

from app.models.profile import Profile
from app.services.supabase_client import get_supabase

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Base exception for authentication errors."""


class AuthService:
    """Manages Supabase user authentication and profile state."""

    async def sign_up(
        self,
        email: str,
        password: str,
        display_name: str,
        vehicle_type: str = "bike",
        vehicle_name: str | None = None,
    ) -> Profile:
        """Register a new user and create their rider profile."""
        supabase = await get_supabase()
        try:
            res = await supabase.auth.sign_up({"email": email, "password": password})
            if not res.user:
                raise AuthError("Sign up failed: no user returned")

            # When "Confirm email" is on, there is no session yet — the
            # 0002 trigger already created the profile row server-side.
            # Tell the user to confirm instead of hitting RLS as anon.
            if not res.session:
                raise AuthError(
                    "Account created — check your email for a confirmation link, "
                    "then log in."
                )

            user_id = res.user.id
            profile = Profile(
                id=user_id,
                display_name=display_name.strip() or "Rider",
                vehicle_type=vehicle_type if vehicle_type in ("bike", "car") else "bike",
                vehicle_name=vehicle_name.strip() if vehicle_name else None,
            )

            # Top up the trigger-created row with display name / vehicle.
            # Tolerate RLS hiccups here: the row already exists server-side.
            try:
                await supabase.table("profiles").upsert(profile.to_dict()).execute()
            except Exception as e:
                logger.warning("Profile top-up after sign-up failed: %s", e)
            return profile
        except Exception as e:
            logger.error("Sign up error: %s", e)
            raise AuthError(str(e)) from e

    async def sign_in(self, email: str, password: str) -> Profile:
        """Authenticate user with email and password and fetch profile."""
        supabase = await get_supabase()
        try:
            res = await supabase.auth.sign_in_with_password({"email": email, "password": password})
            if not res.user:
                raise AuthError("Invalid email or password")

            return await self.get_profile(res.user.id)
        except Exception as e:
            logger.error("Sign in error: %s", e)
            raise AuthError(str(e)) from e

    async def sign_out(self) -> None:
        """Sign out the current user."""
        supabase = await get_supabase()
        try:
            await supabase.auth.sign_out()
        except Exception as e:
            logger.error("Sign out error: %s", e)
            raise AuthError(str(e)) from e

    async def get_current_user_id(self) -> str | None:
        """Get the authenticated user's ID or None if not logged in."""
        supabase = await get_supabase()
        try:
            session = await supabase.auth.get_session()
            if session and session.user:
                return session.user.id
            return None
        except Exception:
            return None

    async def get_profile(self, user_id: str) -> Profile:
        """Fetch a rider's profile by ID."""
        supabase = await get_supabase()
        try:
            res = await supabase.table("profiles").select("*").eq("id", user_id).single().execute()
            if not res.data:
                return Profile(id=user_id, display_name="Rider")
            return Profile.from_dict(res.data)
        except Exception as e:
            logger.warning("Failed to fetch profile for %s: %s", user_id, e)
            return Profile(id=user_id, display_name="Rider")

    async def update_profile(
        self,
        user_id: str,
        display_name: str | None = None,
        vehicle_type: str | None = None,
        vehicle_name: str | None = None,
        avatar_url: str | None = None,
    ) -> Profile:
        """Update fields on the rider's profile."""
        supabase = await get_supabase()
        updates: dict = {}
        if display_name is not None:
            updates["display_name"] = display_name.strip()
        if vehicle_type is not None and vehicle_type in ("bike", "car"):
            updates["vehicle_type"] = vehicle_type
        if vehicle_name is not None:
            updates["vehicle_name"] = vehicle_name.strip()
        if avatar_url is not None:
            updates["avatar_url"] = avatar_url

        try:
            res = (
                await supabase.table("profiles")
                .update(updates)
                .eq("id", user_id)
                .single()
                .execute()
            )
            return Profile.from_dict(res.data)
        except Exception as e:
            logger.error("Profile update error: %s", e)
            raise AuthError(str(e)) from e

    async def sign_in_with_google(self) -> str:
        """Get the OAuth URL for Google sign-in."""
        supabase = await get_supabase()
        res = await supabase.auth.get_oauth_sign_in_url({"provider": "google"})
        return res.url

    # TODO: Apple Sign-In is NOT in v1 (requires a paid Apple Developer account).
    # Do not build a fake button or stub. Leave for v2.
