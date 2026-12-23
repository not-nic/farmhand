"""
Unit Tests for the identity provider callback API route.
"""

import logging

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import UserRepository
from src.api.core.schema.users import ProviderProfile
from src.api.core.security import Security
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from tests.conftest import PROVIDER_USER_ID

BODY = {
    "code": "unit-testing-authorization-code",
    "code_verifier": "unit-testing-code-verifier-0123456789abcdefghij",
    "redirect_uri": "https://testserver/auth/callback/github",
}
PROFILE = ProviderProfile(
    provider_user_id="new-provider-account",
    username="new-provider-user",
    name="New Provider User",
    email="new-provider-user@example.com",
)


class TestProviderCallbackRoutes:
    url = f"{settings.API_V1_STR}/auth"

    @pytest.fixture
    def get_profile(self, mocker):
        """
        Fixture that makes every provider return PROFILE for a code.
        :param mocker: pytest mocker
        :return: (AsyncMock) the provider's get_profile, to change what it returns or raises.
        """
        get_profile = mocker.AsyncMock(return_value=PROFILE)
        mocker.patch(
            "src.api.services.auth.auth_service.get_provider",
            return_value=mocker.Mock(get_profile=get_profile),
        )
        return get_profile

    def test_first_login_creates_a_user_from_the_profile(self, auth_client, get_profile):
        """
        Test that a first login creates a user whose details are the provider profile.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        """
        token = auth_client.post(f"{self.url}/github/callback", json=BODY).json()["access_token"]

        me = auth_client.get(
            f"{settings.API_V1_STR}/users/me", headers={"Authorization": f"Bearer {token}"}
        ).json()

        assert (me["username"], me["name"], me["email"]) == (
            PROFILE.username,
            PROFILE.name,
            PROFILE.email,
        )

    def test_returning_user_is_updated_and_keeps_their_id(
        self, auth_client, get_profile, provider_user
    ):
        """
        Test that a returning user gets the new profile details and the same user id.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param provider_user: the provider user fixture
        """
        get_profile.return_value = PROFILE.model_copy(
            update={"provider_user_id": PROVIDER_USER_ID, "username": "renamed"}
        )

        token = auth_client.post(f"{self.url}/github/callback", json=BODY).json()["access_token"]

        me = auth_client.get(
            f"{settings.API_V1_STR}/users/me", headers={"Authorization": f"Bearer {token}"}
        ).json()
        assert me["username"] == "renamed"
        assert Security.decode_jwt(token).sub == provider_user.id

    def test_same_profile_from_two_providers_is_two_users(self, auth_client, get_profile):
        """
        Test that the same profile signing in with GitHub and with Discord gives different users.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        """
        discord_body = {**BODY, "redirect_uri": "https://testserver/auth/callback/discord"}

        github = auth_client.post(f"{self.url}/github/callback", json=BODY).json()
        discord = auth_client.post(f"{self.url}/discord/callback", json=discord_body).json()

        github_id = Security.decode_jwt(github["access_token"]).sub
        assert github_id != Security.decode_jwt(discord["access_token"]).sub

    async def test_inactive_provider_user_gets_no_session(
        self, auth_client, get_profile, provider_user, db
    ):
        """
        Test that an inactive provider user is refused with a 401 and no refresh cookie.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param provider_user: the provider user fixture
        :param db: database session fixture
        """
        get_profile.return_value = PROFILE.model_copy(update={"provider_user_id": PROVIDER_USER_ID})
        await UserRepository(db).update(provider_user, is_active=False)

        response = auth_client.post(f"{self.url}/github/callback", json=BODY)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "set-cookie" not in response.headers

    @pytest.mark.parametrize(
        "outcome, expected_status",
        [
            ({"return_value": None}, status.HTTP_400_BAD_REQUEST),
            ({"side_effect": ServiceUnavailableError("down")}, status.HTTP_502_BAD_GATEWAY),
        ],
    )
    def test_provider_failure_returns_an_error(
        self, auth_client, get_profile, outcome, expected_status
    ):
        """
        Test that a refused code is a 400 and an unavailable provider is a 502.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param outcome: (dict) what the provider returns or raises
        :param expected_status: (int) the expected status code
        """
        get_profile.configure_mock(**outcome)

        response = auth_client.post(f"{self.url}/github/callback", json=BODY)

        assert response.status_code == expected_status

    @pytest.mark.parametrize(
        "redirect_uri",
        [
            "https://evil.example.com/auth/callback/github",
            "https://testserver/auth/callback/discord",
        ],
    )
    def test_redirect_uri_that_is_not_allowed_never_reaches_the_provider(
        self, auth_client, get_profile, redirect_uri
    ):
        """
        Test that a redirect URI that isn't allowlisted for GitHub is a 400 with no code exchange.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param redirect_uri: (str) the redirect URI to send to the GitHub callback
        """
        body = {**BODY, "redirect_uri": redirect_uri}

        response = auth_client.post(f"{self.url}/github/callback", json=body)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        get_profile.assert_not_called()

    @pytest.mark.parametrize(
        "provider, changes", [("gitlab", {}), ("github", {"code_verifier": "short"})]
    )
    def test_unknown_provider_or_bad_verifier_returns_422(
        self, auth_client, get_profile, provider, changes
    ):
        """
        Test that an unknown provider or an invalid PKCE verifier is a 422.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param provider: (str) the provider in the URL
        :param changes: (dict) the body fields to change
        """
        response = auth_client.post(f"{self.url}/{provider}/callback", json={**BODY, **changes})

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_rejected_request_does_not_log_the_code_or_verifier(
        self, auth_client, get_profile, caplog
    ):
        """
        Test that the code and verifier of a rejected request body are not logged.
        :param auth_client: a signed out test client
        :param get_profile: the provider's get_profile, returning PROFILE
        :param caplog: pytest log capture
        """
        caplog.set_level(logging.DEBUG)
        body = {**BODY, "code": "secret-code", "code_verifier": "secret-verifier"}

        auth_client.post(f"{self.url}/github/callback", json=body)

        assert "secret-code" not in caplog.text
        assert "secret-verifier" not in caplog.text
