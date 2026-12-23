"""
Unit Tests for the identity provider callback API route.
"""

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import UserRepository
from tests.conftest import (
    GITHUB_ACCESS_TOKEN,
    NEW_GITHUB_ID,
    RETURNING_GITHUB_ID,
)


class TestProviderCallbackRoutes:
    async def test_callback_returns_the_login_response(
        self, post_callback, mock_github, github_user
    ):
        """
        Test that a successful callback returns the same body as a login.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param github_user: GitHub user fixture
        """
        mock_github(login=github_user.username)

        response = post_callback()

        assert (response.status_code, set(response.json())) == (
            status.HTTP_200_OK,
            {"access_token", "token_type", "expires_in"},
        )

    async def test_callback_sets_the_refresh_cookie_like_a_login(
        self, post_callback, mock_github, github_user
    ):
        """
        Test that a successful callback sets the HttpOnly refresh token cookie.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param github_user: GitHub user fixture
        """
        mock_github(login=github_user.username)

        response = post_callback()

        assert "httponly" in response.headers["set-cookie"].lower()
        assert response.cookies["farmhand_refresh"]

    async def test_callback_never_returns_the_provider_token(
        self, post_callback, mock_github, github_user
    ):
        """
        Test that the provider's access token is not in the response.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param github_user: GitHub user fixture
        """
        mock_github(login=github_user.username)

        response = post_callback()

        assert GITHUB_ACCESS_TOKEN not in response.text + str(response.headers)

    @pytest.mark.parametrize(
        "field, expected",
        [
            ("username", "new-github-user"),
            ("name", "New GitHub User"),
            ("email_address", "github-user@github.com"),
            ("avatar_url", "https://avatars.example.com/github-user.png"),
        ],
    )
    async def test_callback_creates_a_new_user_from_the_profile(
        self, post_callback, mock_github, get_new_user, field, expected
    ):
        """
        Test that a first login creates a user with the field from the GitHub profile.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param get_new_user: function getting the user created for the new GitHub id
        :param field: (str) the user field to check
        :param expected: (str) the value from the profile
        """
        mock_github(id=int(NEW_GITHUB_ID), login="new-github-user", name="New GitHub User")

        post_callback()

        assert getattr(await get_new_user(), field) == expected

    async def test_callback_new_user_without_name_uses_username(
        self, post_callback, mock_github, get_new_user
    ):
        """
        Test that a first login with no display name creates a user named after their username.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param get_new_user: function getting the user created for the new GitHub id
        """
        mock_github(id=int(NEW_GITHUB_ID), login="nameless-github-user", name=None)

        post_callback()

        assert (await get_new_user()).name == "nameless-github-user"

    @pytest.mark.parametrize("field", ["email_address", "avatar_url"])
    async def test_callback_new_user_without_email_or_picture_stores_null(
        self, post_callback, mock_github, get_new_user, field
    ):
        """
        Test that a first login with no verified email or picture stores null for the field.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param get_new_user: function getting the user created for the new GitHub id
        :param field: (str) the user field to check
        """
        mock_github(id=int(NEW_GITHUB_ID), login="bare-github-user", avatar_url=None, emails=[])

        post_callback()

        assert getattr(await get_new_user(), field) is None

    async def test_callback_new_user_can_share_username_and_email(
        self, post_callback, mock_github, get_new_user, unit_test_user
    ):
        """
        Test that a first login succeeds when the username and email match a password account.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param get_new_user: function getting the user created for the new GitHub id
        :param unit_test_user: the unit test user fixture, who shares the new user's details
        """
        email = [{"email": unit_test_user.email_address, "primary": True, "verified": True}]
        mock_github(id=int(NEW_GITHUB_ID), login=unit_test_user.username, emails=email)

        response = post_callback()

        assert response.status_code == status.HTTP_200_OK
        assert (await get_new_user()).id != unit_test_user.id

    async def test_callback_returning_user_is_updated(
        self, post_callback, mock_github, returning_github_user, db
    ):
        """
        Test that a returning user has their username, email and avatar URL updated on login.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param returning_github_user: returning GitHub user fixture
        :param db: database session fixture
        """
        mock_github(
            id=int(RETURNING_GITHUB_ID), login="renamed-github-user", emails=[], avatar_url=None
        )

        post_callback()

        await UserRepository(db).refresh(returning_github_user)
        assert (
            returning_github_user.username,
            returning_github_user.email_address,
            returning_github_user.avatar_url,
        ) == (
            "renamed-github-user",
            None,
            None,
        )

    async def test_callback_returning_user_is_not_duplicated(
        self, post_callback, mock_github, returning_github_user, db
    ):
        """
        Test that no new user is created when a returning user logs in.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param returning_github_user: returning GitHub user fixture
        :param db: database session fixture
        """
        mock_github(id=int(RETURNING_GITHUB_ID), login=returning_github_user.username)
        user_count = len(await UserRepository(db).all())

        post_callback()

        assert len(await UserRepository(db).all()) == user_count

    async def test_callback_simultaneous_first_logins_use_the_existing_user(
        self, post_callback, mock_github, identity_lookup_misses_once, returning_github_user, db
    ):
        """
        Test that a first login whose identity another request created gets a session, not a 500.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param identity_lookup_misses_once: fixture making the first identity lookup miss
        :param returning_github_user: returning GitHub user fixture
        :param db: database session fixture
        """
        mock_github(id=int(RETURNING_GITHUB_ID), login=returning_github_user.username)
        user_count = len(await UserRepository(db).all())

        response = post_callback()

        assert response.status_code == status.HTTP_200_OK
        assert len(await UserRepository(db).all()) == user_count

    async def test_callback_inactive_user_gets_no_session(
        self, post_callback, mock_github, inactive_github_user
    ):
        """
        Test that an inactive user is refused with no refresh cookie.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param inactive_github_user: inactive GitHub user fixture
        """
        mock_github(id=222222, login="renamed-inactive-user")

        response = post_callback()

        assert (response.status_code, response.json()) == (
            status.HTTP_401_UNAUTHORIZED,
            {"detail": "User is not active"},
        )
        assert "set-cookie" not in response.headers

    async def test_callback_inactive_user_profile_is_not_updated(
        self, post_callback, mock_github, inactive_github_user, db
    ):
        """
        Test that an inactive user keeps their stored username when they try to log in.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param inactive_github_user: inactive GitHub user fixture
        :param db: database session fixture
        """
        username = inactive_github_user.username
        mock_github(id=222222, login="renamed-inactive-user")

        post_callback()

        await UserRepository(db).refresh(inactive_github_user)
        assert inactive_github_user.username == username

    @pytest.mark.parametrize(
        "mock_arguments, expected_status, expected_detail",
        [
            (
                {"token": {"error": "bad_verification_code"}},
                status.HTTP_400_BAD_REQUEST,
                "The sign in code was rejected",
            ),
            (
                {"token": {"error": "incorrect_client_credentials"}},
                status.HTTP_502_BAD_GATEWAY,
                "The sign in provider is unavailable",
            ),
            (
                {"token_status": 500},
                status.HTTP_502_BAD_GATEWAY,
                "The sign in provider is unavailable",
            ),
            (
                {"token": "<html>not json</html>"},
                status.HTTP_502_BAD_GATEWAY,
                "The sign in provider is unavailable",
            ),
            (
                {"user": {"login": "no-id"}},
                status.HTTP_502_BAD_GATEWAY,
                "The sign in provider is unavailable",
            ),
        ],
    )
    async def test_callback_provider_failure_returns_detail(
        self, post_callback, mock_github, mock_arguments, expected_status, expected_detail
    ):
        """
        Test that a rejected code is a 400 and an unusable provider response is a 502.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param mock_arguments: (dict) the responses GitHub gives
        :param expected_status: (int) the expected status code
        :param expected_detail: (str) the expected error message
        """
        mock_github(**mock_arguments)

        response = post_callback()

        assert (response.status_code, response.json()) == (
            expected_status,
            {"detail": expected_detail},
        )

    async def test_callback_unreachable_provider_returns_502(
        self, post_callback, mock_github, mocker
    ):
        """
        Test that a provider that can't be reached returns a 502.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param mocker: pytest mocker
        """
        mocker.patch(
            "src.api.services.providers.github.GithubProvider.TOKEN_URL", "http://127.0.0.1:1/"
        )

        assert post_callback().status_code == status.HTTP_502_BAD_GATEWAY

    @pytest.mark.parametrize(
        "redirect_uri",
        [
            "https://evil.example.com/auth/callback/github",
            "https://testserver/auth/callback/github/",
            "https://testserver/auth/callback/github?next=/farms",
            "http://testserver/auth/callback/github",
            "https://TESTSERVER/auth/callback/github",
            "https://testserver/auth/callback/discord",
        ],
    )
    async def test_callback_redirect_uri_not_on_the_allowlist_never_contacts_the_provider(
        self, post_callback, mock_github, httpserver, redirect_uri
    ):
        """
        Test that a redirect URI not on the allowlist is a 400 and GitHub is never called.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param httpserver: pytest-httpserver fixture
        :param redirect_uri: (str) the redirect URI to send
        """
        mock_github()

        response = post_callback(redirect_uri=redirect_uri)

        assert (response.status_code, response.json(), httpserver.log) == (
            status.HTTP_400_BAD_REQUEST,
            {"detail": "Redirect URI is not allowed"},
            [],
        )

    async def test_callback_redirect_uri_for_another_provider_never_contacts_the_provider(
        self, post_callback, mock_github, httpserver, mocker
    ):
        """
        Test that an allowlisted redirect URI is refused when it is another provider's callback.
        :param post_callback: function posting the code to the callback route
        :param mock_github: function serving GitHub's endpoints locally
        :param httpserver: pytest-httpserver fixture
        :param mocker: pytest mocker
        """
        other_provider_uri = "https://testserver/auth/callback/discord"
        mocker.patch.object(settings, "ALLOWED_REDIRECT_URIS", [other_provider_uri])
        mock_github()

        response = post_callback(redirect_uri=other_provider_uri)

        assert (response.status_code, httpserver.log) == (status.HTTP_400_BAD_REQUEST, [])

    @pytest.mark.parametrize(
        "provider, fields",
        [
            ("gitlab", {}),
            ("github", {"code": None}),
            ("github", {"code": ""}),
            ("github", {"code_verifier": None}),
            ("github", {"code_verifier": "short"}),
            ("github", {"code_verifier": "!" * 43}),
            ("github", {"redirect_uri": None}),
            ("github", {"state": "extra-field"}),
        ],
    )
    async def test_callback_invalid_request_returns_422(self, post_callback, provider, fields):
        """
        Test that an unknown provider or an invalid body is a 422 with the error in detail.
        :param post_callback: function posting the code to the callback route
        :param provider: (str) the provider in the URL
        :param fields: (dict) the body fields to change
        """
        response = post_callback(provider, **fields)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert isinstance(response.json()["detail"], str)

    async def test_callback_invalid_request_does_not_log_the_code_or_verifier(
        self, post_callback, caplog
    ):
        """
        Test that a bad body's validation error doesn't log the code or verifier.
        :param post_callback: function posting the code to the callback route
        :param caplog: pytest log capture
        """
        post_callback(code="secret-authorization-code", code_verifier="secret-verifier")

        assert "secret-authorization-code" not in caplog.text
        assert "secret-verifier" not in caplog.text
