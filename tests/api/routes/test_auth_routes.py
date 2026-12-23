"""
Unit Tests for the Auth API Routes.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import RefreshTokenRepository
from tests.conftest import UNIT_TESTING_PASSWORD


class TestAuthRoutes:
    url = f"{settings.API_V1_STR}/auth"

    def test_login_without_credentials(self, auth_client):
        """
        Test logging into the Farmhand service with a username and password
        with incorrect credentials and assert a 401 error is returned.
        :param auth_client: FastAPI client
        """

        payload = {"username": "notauser", "password": "notapassword"}

        response = auth_client.post(url=f"{self.url}/login", json=payload)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json() == {"detail": "Username or password is incorrect"}

    def test_login_with_credentials(self, auth_client, unit_test_user):
        """
        Test logging into the Farmhand service with a username and password
        with the correct credentials and asset a 200 success.
        :param auth_client: FastAPI client
        :param unit_test_user: the unit test user fixture
        """

        payload = {"username": "unit-testing-user", "password": "unit-testing-password"}

        response = auth_client.post(url=f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_200_OK
        assert set(response.json()) == {"access_token", "token_type", "expires_in"}

    def test_login_response_expires_in_matches_access_token_lifetime(self, login_response):
        """
        Test that the login response gives the access token lifetime in seconds.
        :param login_response: the login response of the password user
        """
        assert login_response.json()["expires_in"] == 900

    @pytest.mark.parametrize(
        "attribute", ["httponly", "secure", "samesite=lax", "path=/api/v1/auth", "expires="]
    )
    def test_login_sets_refresh_cookie_attribute(self, login_response, attribute):
        """
        Test that the refresh token cookie is set with the attribute.
        :param login_response: the login response of the password user
        :param attribute: (str) the cookie attribute to look for
        """
        assert attribute in login_response.headers["set-cookie"].lower()

    @pytest.mark.asyncio
    async def test_login_stores_only_the_hash_of_the_refresh_token(
        self, refresh_token, get_token_row
    ):
        """
        Test that the stored token is a hash of the refresh token rather than the token itself.
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        """
        assert (await get_token_row(refresh_token)).token_hash != refresh_token

    @pytest.mark.asyncio
    async def test_login_deletes_the_users_expired_tokens(
        self, auth_client, password_user, refresh_token, get_token_row, db
    ):
        """
        Test that an expired refresh token is deleted the next time its user logs in.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        expired_row = await get_token_row(refresh_token)
        await RefreshTokenRepository(db).update(
            expired_row, expires_at=datetime.now(UTC) - timedelta(seconds=1)
        )
        payload = {"username": password_user.username, "password": UNIT_TESTING_PASSWORD}

        auth_client.post(f"{self.url}/login", json=payload)

        assert await get_token_row(refresh_token) is None

    @pytest.mark.parametrize(
        "user_fixture", ["github_user", "github_user_named_like_service_user", "inactive_user"]
    )
    def test_login_rejects_user_who_cannot_log_in_with_a_password(
        self, auth_client, request, user_fixture
    ):
        """
        Test that a user with no password, or who is inactive, can't log in with a password.
        :param auth_client: FastAPI client
        :param request: pytest request, used to get the user fixture
        :param user_fixture: (str) name of the user fixture to log in as
        """
        user = request.getfixturevalue(user_fixture)
        payload = {"username": user.username, "password": "unit-testing-password"}

        response = auth_client.post(url=f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json() == {"detail": "Username or password is incorrect"}
