"""
Unit Tests for logging out on the Auth API Routes.
"""

import pytest
from fastapi import status


class TestLogoutRoutes:
    @pytest.mark.parametrize("token_source", [None, "unknown-refresh-token", "refresh_token"])
    def test_logout_returns_204_and_clears_the_cookie(
        self, post_with_refresh_token, request, token_source
    ):
        """
        Test that logging out returns a 204 that deletes the cookie, whatever token is sent.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param request: pytest request, used to get the refresh token fixture
        :param token_source: (str | None) the refresh token to send, or its fixture name
        """
        token = (
            request.getfixturevalue(token_source)
            if token_source == "refresh_token"
            else token_source
        )

        response = post_with_refresh_token("logout", token)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert "max-age=0" in response.headers["set-cookie"].lower()

    def test_logout_needs_no_access_token(
        self, auth_client, post_with_refresh_token, refresh_token, forge_token, password_user
    ):
        """
        Test that logging out works when the access token has expired.
        :param auth_client: a signed out test client
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        :param forge_token: function signing an access token with the given claims
        :param password_user: the password user fixture
        """
        expired_token = forge_token(password_user, exp=1)
        auth_client.headers["Authorization"] = f"Bearer {expired_token}"

        response = post_with_refresh_token("logout", refresh_token)

        assert response.status_code == status.HTTP_204_NO_CONTENT

    def test_logout_revokes_the_session(self, post_with_refresh_token, refresh_token):
        """
        Test that the refresh token can't be used after logging out.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param refresh_token: the refresh token from logging in
        """
        post_with_refresh_token("logout", refresh_token)

        response = post_with_refresh_token("refresh", refresh_token)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_logout_revokes_every_token_in_the_session(
        self, post_with_refresh_token, rotated_tokens, get_token_row
    ):
        """
        Test that logging out with the newest token also revokes the older tokens of the session.
        :param post_with_refresh_token: function posting to an auth route with a given refresh token
        :param rotated_tokens: the old and new refresh token of a refreshed session
        :param get_token_row: function reading the stored row of a refresh token
        """
        old_token, new_token = rotated_tokens

        post_with_refresh_token("logout", new_token)

        assert (await get_token_row(old_token)).revoked_at is not None
