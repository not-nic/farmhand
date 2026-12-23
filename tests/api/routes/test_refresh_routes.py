"""
Unit Tests for refreshing and rotating tokens on the Auth API Routes.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import RefreshTokenRepository, UserRepository


class TestRefreshRoutes:
    def test_refresh_returns_a_new_access_token(self, post_with_refresh_token, refresh_token):
        """
        Test that refreshing returns the access token body, and no refresh token.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        """
        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == status.HTTP_200_OK
        assert set(response.json()) == {"access_token", "token_type", "expires_in"}

    def test_refresh_replaces_the_refresh_token(self, post_with_refresh_token, refresh_token):
        """
        Test that refreshing sets a new refresh token cookie.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        """
        response = post_with_refresh_token("refresh", refresh_token)

        assert response.cookies["farmhand_refresh"] != refresh_token

    @pytest.mark.parametrize("token", [None, "unknown-refresh-token"])
    def test_refresh_without_a_valid_token_returns_401_and_clears_the_cookie(
        self, post_with_refresh_token, token
    ):
        """
        Test that a missing or unknown refresh token returns a 401 that deletes the cookie.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param token: (str | None) the refresh token to send
        """
        response = post_with_refresh_token("refresh", token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "max-age=0" in response.headers["set-cookie"].lower()

    @pytest.mark.asyncio
    async def test_refresh_keeps_the_session_of_the_old_token(
        self, post_with_refresh_token, refresh_token, get_token_row
    ):
        """
        Test that the new refresh token belongs to the same session as the one it replaced.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        """
        response = post_with_refresh_token("refresh", refresh_token)

        new_row = await get_token_row(response.cookies["farmhand_refresh"])
        assert new_row.session_id == (await get_token_row(refresh_token)).session_id

    @pytest.mark.asyncio
    async def test_refresh_restarts_the_token_lifetime(
        self, post_with_refresh_token, refresh_token, get_token_row, db
    ):
        """
        Test that the new refresh token lasts the full lifetime, not what was left of the old one.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        old_row = await get_token_row(refresh_token)
        await RefreshTokenRepository(db).update(
            old_row, expires_at=datetime.now(UTC) + timedelta(days=1)
        )

        response = post_with_refresh_token("refresh", refresh_token)

        new_row = await get_token_row(response.cookies["farmhand_refresh"])
        assert new_row.expires_at > datetime.now(UTC) + settings.REFRESH_TOKEN_LIFETIME - timedelta(
            minutes=1
        )

    @pytest.mark.asyncio
    async def test_refresh_caps_the_token_at_the_session_expiry(
        self, post_with_refresh_token, refresh_token, get_token_row, db
    ):
        """
        Test that a refresh token never outlives its session, and copies the session expiry.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        old_row = await get_token_row(refresh_token)
        session_expires_at = datetime.now(UTC) + timedelta(days=1)
        await RefreshTokenRepository(db).update(old_row, session_expires_at=session_expires_at)

        response = post_with_refresh_token("refresh", refresh_token)

        new_row = await get_token_row(response.cookies["farmhand_refresh"])
        assert (new_row.expires_at, new_row.session_expires_at) == (
            session_expires_at,
            session_expires_at,
        )

    @pytest.mark.asyncio
    async def test_login_starts_a_session_lasting_the_session_lifetime(
        self, refresh_token, get_token_row
    ):
        """
        Test that a new session ends the session lifetime after login.
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        """
        row = await get_token_row(refresh_token)

        assert row.session_expires_at > datetime.now(UTC) + settings.REFRESH_SESSION_LIFETIME - (
            timedelta(minutes=1)
        )

    def test_refresh_twice_with_the_same_token_gives_each_request_its_own_token(
        self, post_with_refresh_token, refresh_token
    ):
        """
        Test that two requests sending the same token each get a different new token.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        """
        first = post_with_refresh_token("refresh", refresh_token)
        second = post_with_refresh_token("refresh", refresh_token)

        assert second.status_code == status.HTTP_200_OK
        assert first.cookies["farmhand_refresh"] != second.cookies["farmhand_refresh"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "seconds_since_use, expected_status",
        [(5, status.HTTP_200_OK), (60, status.HTTP_401_UNAUTHORIZED)],
    )
    async def test_reusing_a_token_only_works_inside_the_grace_period(
        self,
        post_with_refresh_token,
        refresh_token,
        get_token_row,
        db,
        seconds_since_use,
        expected_status,
    ):
        """
        Test that a used token can be exchanged again 5 seconds after use, but not after a minute.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        :param seconds_since_use: (int) how long ago the token was used
        :param expected_status: (int) the expected status code of the second refresh
        """
        post_with_refresh_token("refresh", refresh_token)
        used_row = await get_token_row(refresh_token)
        await RefreshTokenRepository(db).update(
            used_row, used_at=datetime.now(UTC) - timedelta(seconds=seconds_since_use)
        )

        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == expected_status

    @pytest.mark.asyncio
    async def test_reuse_after_the_grace_period_revokes_the_session_before_the_401(
        self, post_with_refresh_token, rotated_tokens, get_token_row
    ):
        """
        Test that reusing a token saves the session revocation despite the 401.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param rotated_tokens: the old and new refresh token of a refreshed session
        :param get_token_row: function reading the stored row of a refresh token
        """
        old_token, new_token = rotated_tokens

        post_with_refresh_token("refresh", old_token)

        assert (await get_token_row(new_token)).revoked_at is not None

    def test_reuse_after_the_grace_period_stops_the_new_token_working(
        self, post_with_refresh_token, rotated_tokens
    ):
        """
        Test that the token which replaced a reused token can no longer be refreshed.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param rotated_tokens: the old and new refresh token of a refreshed session
        """
        old_token, new_token = rotated_tokens
        post_with_refresh_token("refresh", old_token)

        response = post_with_refresh_token("refresh", new_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_revoked_token_gets_no_grace_period(
        self, post_with_refresh_token, refresh_token, get_token_row, db
    ):
        """
        Test that a token used a second ago is refused when it has been revoked.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        now = datetime.now(UTC)
        row = await get_token_row(refresh_token)
        await RefreshTokenRepository(db).update(
            row, used_at=now - timedelta(seconds=1), revoked_at=now
        )

        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_refresh_is_refused_when_another_token_in_the_session_is_revoked(
        self, post_with_refresh_token, rotated_tokens, get_token_row, db
    ):
        """
        Test that an unrevoked token is refused when its session has a revoked token.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param rotated_tokens: the old and new refresh token of a refreshed session
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        old_token, new_token = rotated_tokens
        await RefreshTokenRepository(db).update(
            await get_token_row(old_token), revoked_at=datetime.now(UTC)
        )

        response = post_with_refresh_token("refresh", new_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_expired_token_returns_401(
        self, post_with_refresh_token, refresh_token, get_token_row, db
    ):
        """
        Test that a refresh token past its expiry is refused.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        row = await get_token_row(refresh_token)
        await RefreshTokenRepository(db).update(
            row, expires_at=datetime.now(UTC) - timedelta(seconds=1)
        )

        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_inactive_user_returns_401(
        self, post_with_refresh_token, refresh_token, password_user, db
    ):
        """
        Test that a refresh token is refused once its user has been made inactive.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param password_user: the password user fixture
        :param db: database session fixture
        """
        await UserRepository(db).update(password_user, is_active=False)

        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
