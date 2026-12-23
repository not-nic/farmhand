"""
Unit Tests for the Auth API Routes.
"""

import pytest
from fastapi import status

from src.api.core.config import settings
from tests.conftest import UNIT_TESTING_PASSWORD, UNIT_TESTING_USER


class TestAuthRoutes:
    url = f"{settings.API_V1_STR}/auth"

    @pytest.fixture
    def login(self, auth_client, unit_test_user):
        """
        Fixture for the response of logging the unit test user in, which sets the refresh cookie.
        :param auth_client: a signed out test client
        :param unit_test_user: the unit test user fixture
        :return: (Response) the login response.
        """
        payload = {"username": UNIT_TESTING_USER, "password": UNIT_TESTING_PASSWORD}
        return auth_client.post(f"{self.url}/login", json=payload)

    def test_login_without_credentials(self, auth_client):
        """
        Test that a 401 is returned when the credentials are incorrect.
        :param auth_client: a signed out test client
        """
        payload = {"username": "notauser", "password": "notapassword"}

        response = auth_client.post(f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_login_with_credentials(self, login):
        """
        Test that a 200 with an access token is returned when the credentials are correct.
        :param login: the login response
        """
        assert login.status_code == status.HTTP_200_OK
        assert set(login.json()) == {"access_token", "token_type", "expires_in"}

    def test_login_sets_a_secure_refresh_cookie(self, login):
        """
        Test that the refresh cookie is HttpOnly, Secure, SameSite=Lax and limited to the auth path.
        :param login: the login response
        """
        cookie = login.headers["set-cookie"].lower()

        assert all(
            attribute in cookie
            for attribute in ("httponly", "secure", "samesite=lax", "path=/api/v1/auth")
        )

    @pytest.mark.parametrize("user_fixture", ["provider_user", "inactive_user"])
    def test_login_rejects_user_who_cannot_log_in_with_a_password(
        self, auth_client, request, user_fixture
    ):
        """
        Test that a user with no password, or who is inactive, can't log in with a password.
        :param auth_client: a signed out test client
        :param request: pytest request, used to get the user fixture
        :param user_fixture: (str) name of the user fixture to log in as
        """
        user = request.getfixturevalue(user_fixture)
        payload = {"username": user.username, "password": UNIT_TESTING_PASSWORD}

        response = auth_client.post(f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_with_the_cookie_returns_an_access_token(self, auth_client, login):
        """
        Test that refreshing with the cookie from logging in returns an access token.
        :param auth_client: a signed out test client, holding the cookie from logging in
        :param login: the login response
        """
        response = auth_client.post(f"{self.url}/refresh")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["access_token"]

    def test_refresh_without_the_cookie_returns_401_and_clears_it(self, auth_client):
        """
        Test that refreshing with no cookie is a 401 that also deletes the refresh cookie.
        :param auth_client: a signed out test client
        """
        response = auth_client.post(f"{self.url}/refresh")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "max-age=0" in response.headers["set-cookie"].lower()

    def test_refresh_after_logout_returns_401(self, auth_client, login):
        """
        Test that logging out returns 204 and the old refresh token can no longer refresh.
        :param auth_client: a signed out test client, holding the cookie from logging in
        :param login: the login response
        """
        old_cookie = {"Cookie": f"farmhand_refresh={login.cookies['farmhand_refresh']}"}

        logout = auth_client.post(f"{self.url}/logout")
        refresh = auth_client.post(f"{self.url}/refresh", headers=old_cookie)

        assert logout.status_code == status.HTTP_204_NO_CONTENT
        assert refresh.status_code == status.HTTP_401_UNAUTHORIZED
