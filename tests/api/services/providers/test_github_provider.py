"""
Unit Tests for the GitHub identity provider.
"""

import asyncio
import logging
import time

import httpx2
import pytest
from werkzeug.wrappers import Response

from src.api.core.config import settings
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from src.api.services.providers.github import GithubProvider
from tests.conftest import (
    GITHUB_ACCESS_TOKEN,
    GITHUB_REDIRECT_URI,
    PKCE_VERIFIER,
    PRIMARY_VERIFIED_EMAIL,
)

AUTHORIZATION_CODE = "unit-testing-authorization-code"


class TestGithubProvider:
    @staticmethod
    async def get_profile():
        """
        Exchange the test authorization code with GitHub.
        :return: (ProviderProfile) the profile of the GitHub user.
        """
        return await GithubProvider().get_profile(
            AUTHORIZATION_CODE, PKCE_VERIFIER, GITHUB_REDIRECT_URI
        )

    @pytest.mark.parametrize(
        "field, expected",
        [
            ("code", AUTHORIZATION_CODE),
            ("code_verifier", PKCE_VERIFIER),
            ("redirect_uri", GITHUB_REDIRECT_URI),
            ("client_id", settings.GITHUB_CLIENT_ID),
            ("client_secret", settings.GITHUB_CLIENT_SECRET),
        ],
    )
    async def test_token_request_includes_field(self, mock_github, field, expected):
        """
        Test that the token request sent to GitHub includes the field as form data.
        :param mock_github: function serving GitHub's endpoints locally
        :param field: (str) the form field to look for
        :param expected: (str) the value the field has
        """
        httpserver = mock_github()

        await self.get_profile()

        token_request = httpserver.log[0][0]
        assert token_request.form[field] == expected

    async def test_token_request_asks_for_json(self, mock_github):
        """
        Test that the token request asks for a JSON response.
        :param mock_github: function serving GitHub's endpoints locally
        """
        httpserver = mock_github()

        await self.get_profile()

        assert httpserver.log[0][0].headers["Accept"] == "application/json"

    async def test_profile_requests_send_the_access_token_as_a_bearer_token(self, mock_github):
        """
        Test that the user request authenticates with the access token from the code exchange.
        :param mock_github: function serving GitHub's endpoints locally
        """
        httpserver = mock_github()

        await self.get_profile()

        assert httpserver.log[1][0].headers["Authorization"] == f"Bearer {GITHUB_ACCESS_TOKEN}"

    async def test_profile_is_normalised(self, mock_github):
        """
        Test that the GitHub id and login become the provider user id and username.
        :param mock_github: function serving GitHub's endpoints locally
        """
        mock_github(id=9007199254740993, login="octocat")

        profile = await self.get_profile()

        assert (profile.provider_user_id, profile.username) == ("9007199254740993", "octocat")

    async def test_name_is_cut_to_fit_the_column(self, mock_github):
        """
        Test that a display name longer than 255 characters is cut rather than refused.
        :param mock_github: function serving GitHub's endpoints locally
        """
        mock_github(name="n" * 300)

        assert len((await self.get_profile()).name) == 255

    async def test_name_falls_back_to_the_username_when_github_has_none(self, mock_github):
        """
        Test that a user with no display name has their username as their name.
        :param mock_github: function serving GitHub's endpoints locally
        """
        mock_github(login="octocat", name=None)

        assert (await self.get_profile()).name == "octocat"

    @pytest.mark.parametrize(
        "avatar_url, expected",
        [
            (None, None),
            ("https://avatars.example.com/a.png", "https://avatars.example.com/a.png"),
            ("javascript:alert(1)", None),
            ("http://avatars.example.com/a.png", None),
        ],
    )
    async def test_avatar_url_is_kept_only_when_it_is_https(
        self, mock_github, avatar_url, expected
    ):
        """
        Test that the avatar URL is null when GitHub has none or it isn't an https URL.
        :param mock_github: function serving GitHub's endpoints locally
        :param avatar_url: (str | None) the avatar URL GitHub returns
        :param expected: (str | None) the avatar URL in the profile
        """
        mock_github(avatar_url=avatar_url)

        assert (await self.get_profile()).avatar_url == expected

    @pytest.mark.parametrize(
        "emails, expected",
        [
            (PRIMARY_VERIFIED_EMAIL, "github-user@github.com"),
            (
                [
                    {"email": "other@github.com", "primary": False, "verified": True},
                    {"email": "github-user@github.com", "primary": True, "verified": True},
                ],
                "github-user@github.com",
            ),
            ([{"email": "github-user@github.com", "primary": True, "verified": False}], None),
            (
                [
                    {"email": "github-user@github.com", "primary": True, "verified": False},
                    {"email": "other@github.com", "primary": False, "verified": True},
                ],
                None,
            ),
            ([], None),
        ],
    )
    async def test_email_is_only_the_primary_verified_email(self, mock_github, emails, expected):
        """
        Test that the email is the primary verified address, and null when there isn't one.
        :param mock_github: function serving GitHub's endpoints locally
        :param emails: (list[dict]) the addresses GitHub returns
        :param expected: (str | None) the email in the profile
        """
        mock_github(emails=emails)

        assert (await self.get_profile()).email == expected

    @pytest.mark.parametrize("error", ["bad_verification_code", "redirect_uri_mismatch"])
    async def test_rejected_code_returns_none(self, mock_github, error):
        """
        Test that no profile is returned when GitHub's 200 response has an error for the code.
        :param mock_github: function serving GitHub's endpoints locally
        :param error: (str) the error GitHub returns
        """
        mock_github(token={"error": error, "error_description": "The code is bad."})

        assert await self.get_profile() is None

    @pytest.mark.parametrize(
        "mock_arguments",
        [
            {"token": {"error": "incorrect_client_credentials"}},
            {"token": {}},
            {"token": "access_token=form-encoded&token_type=bearer"},
            {"token": {"access_token": "token"}, "token_status": 500},
            {"user": {"login": "no-id"}},
            {"user": {"id": 1, "login": ""}},
            {"user": {"message": "Bad credentials"}, "user_status": 401},
            {"emails": {"message": "Not Found"}, "emails_status": 404},
            {"emails": {"not": "a list"}},
            {"emails": [{"email": "github-user@github.com"}]},
        ],
    )
    async def test_unusable_response_raises_unavailable(self, mock_github, mock_arguments):
        """
        Test that an error status, missing field or misconfigured app raises unavailable.
        :param mock_github: function serving GitHub's endpoints locally
        :param mock_arguments: (dict) the responses GitHub gives
        """
        mock_github(**mock_arguments)

        with pytest.raises(ServiceUnavailableError):
            await self.get_profile()

    async def test_unreachable_provider_raises_unavailable(self, mock_github, mocker):
        """
        Test that a connection failure is reported as the provider being unavailable.
        :param mock_github: function serving GitHub's endpoints locally
        :param mocker: pytest mocker
        """
        mocker.patch.object(GithubProvider, "TOKEN_URL", "http://127.0.0.1:1/token")

        with pytest.raises(ServiceUnavailableError):
            await self.get_profile()

    async def test_slow_provider_raises_unavailable(self, mock_github, httpserver, mocker):
        """
        Test that a response slower than the timeout is reported as the provider being unavailable.
        :param mock_github: function serving GitHub's endpoints locally
        :param httpserver: pytest-httpserver fixture
        :param mocker: pytest mocker
        """
        mocker.patch.object(GithubProvider, "TIMEOUT", httpx2.Timeout(0.1))
        mocker.patch.object(GithubProvider, "TOKEN_URL", httpserver.url_for("/slow"))
        httpserver.expect_request("/slow").respond_with_handler(
            lambda request: (time.sleep(0.3), Response("{}"))[1]
        )

        with pytest.raises(ServiceUnavailableError):
            await self.get_profile()

        # Lets the server finish the slow request so it isn't logged during the next test.
        await asyncio.sleep(0.4)

    async def test_redirects_are_not_followed(self, mock_github, httpserver):
        """
        Test that a redirect from the token endpoint is not followed.
        :param mock_github: function serving GitHub's endpoints locally
        :param httpserver: pytest-httpserver fixture
        """
        httpserver.expect_request("/login/oauth/access_token").respond_with_data(
            "", status=302, headers={"Location": httpserver.url_for("/elsewhere")}
        )

        with pytest.raises(ServiceUnavailableError):
            await self.get_profile()

        assert all(request.path != "/elsewhere" for request, _ in httpserver.log)

    @pytest.mark.parametrize("mock_arguments", [{}, {"token": {"error": "bad_verification_code"}}])
    async def test_secrets_are_not_logged(self, mock_github, caplog, mock_arguments):
        """
        Test that the code, verifier, client secret and access token are not written to the logs.
        :param mock_github: function serving GitHub's endpoints locally
        :param caplog: pytest log capture
        :param mock_arguments: (dict) the responses GitHub gives
        """
        mock_github(**mock_arguments)
        caplog.set_level(logging.DEBUG)

        try:
            await self.get_profile()
        except ServiceUnavailableError:
            pass

        secrets = (
            AUTHORIZATION_CODE,
            PKCE_VERIFIER,
            settings.GITHUB_CLIENT_SECRET,
            GITHUB_ACCESS_TOKEN,
        )
        assert not any(secret in caplog.text for secret in secrets)
