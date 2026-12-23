"""
Unit Tests for the Auth API Routes.
"""

import pytest
from fastapi import status

from src.api.constants import IdentityProvider
from src.api.core.config import settings
from src.api.core.repositories import UserIdentityRepository, UserRepository

NEW_GITHUB_ID = "654321"


class TestAuthRoutes:
    url = f"{settings.API_V1_STR}/auth"

    def test_login_without_credentials(self, client):
        """
        Test logging into the Farmhand service with a username and password
        with incorrect credentials and assert a 401 error is returned.
        :param client: FastAPI client
        """

        payload = {"username": "notauser", "password": "notapassword"}

        response = client.post(url=f"{self.url}/login", json=payload)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json() == {"detail": "Username or password is incorrect"}

    def test_login_with_credentials(self, client, unit_test_user):
        """
        Test logging into the Farmhand service with a username and password
        with the correct credentials and asset a 200 success.
        :param client: FastAPI client
        :param unit_test_user: the unit test user fixture
        """

        payload = {"username": "unit-testing-user", "password": "unit-testing-password"}

        response = client.post(url=f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "login successful"}

    @pytest.mark.parametrize(
        "user_fixture", ["github_user", "github_user_named_like_service_user", "inactive_user"]
    )
    def test_login_rejects_user_who_cannot_log_in_with_a_password(
        self, client, request, user_fixture
    ):
        """
        Test that the wrong password response is returned when a user with no password or who is inactive logs in.
        :param client: FastAPI client
        :param request: pytest request, used to get the user fixture
        :param user_fixture: (str) name of the user fixture to log in as
        """
        user = request.getfixturevalue(user_fixture)
        payload = {"username": user.username, "password": "unit-testing-password"}

        response = client.post(url=f"{self.url}/login", json=payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json() == {"detail": "Username or password is incorrect"}

    @pytest.mark.asyncio
    async def test_login_with_github(self, client, mock_github_login, github_user):
        """
        test logging in with GitHub authentication
        :param client: FastAPI test client
        :param github_user: GitHub user fixture
        """

        response = client.get(f"{self.url}/github")
        mock_github_login.assert_called_once()
        assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT

    @pytest.mark.asyncio
    async def test_github_callback_existing_user(self, client, mock_github_profile, github_user):
        """
        Test github callback and mock logging in a github user.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param github_user: GitHub user fixture
        """
        mock_github_profile(login=github_user.username, name=github_user.name)

        response = client.get(f"{self.url}/github/callback")

        assert response.status_code == status.HTTP_200_OK

    @pytest.mark.asyncio
    async def test_github_callback_new_user_without_name_uses_username(
        self, client, mock_github_profile, db
    ):
        """
        Test that a new GitHub user with no display name is created with their username as their name.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param db: database session fixture
        """
        mock_github_profile(id=NEW_GITHUB_ID, login="nameless-github-user", name=None)

        client.get(f"{self.url}/github/callback")

        assert (await self.get_new_github_user(db)).name == "nameless-github-user"

    @pytest.mark.asyncio
    async def test_github_callback_new_user_without_email_stores_null(
        self, client, mock_github_profile, db
    ):
        """
        Test that a new GitHub user with no email is created with a null email address.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param db: database session fixture
        """
        mock_github_profile(id=NEW_GITHUB_ID, login="no-email-github-user", email=None)

        client.get(f"{self.url}/github/callback")

        assert (await self.get_new_github_user(db)).email_address is None

    @pytest.mark.asyncio
    async def test_github_callback_new_user_stores_avatar_url(
        self, client, mock_github_profile, db
    ):
        """
        Test that a new GitHub user is created with the avatar URL from their GitHub profile.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param db: database session fixture
        """
        mock_github_profile(
            id=NEW_GITHUB_ID, login="avatar-github-user", avatar_url="https://example.com/a.png"
        )

        client.get(f"{self.url}/github/callback")

        assert (await self.get_new_github_user(db)).avatar_url == "https://example.com/a.png"

    @pytest.mark.asyncio
    async def test_github_callback_new_user_can_share_username_and_email(
        self, client, mock_github_profile, db, unit_test_user
    ):
        """
        Test that a new GitHub user is created when their username and email match another account.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param db: database session fixture
        :param unit_test_user: the unit test user fixture, who shares the new user's details
        """
        mock_github_profile(
            id=NEW_GITHUB_ID, login=unit_test_user.username, email=unit_test_user.email_address
        )

        response = client.get(f"{self.url}/github/callback")

        assert response.status_code == status.HTTP_200_OK
        assert (await self.get_new_github_user(db)).id != unit_test_user.id

    @pytest.mark.asyncio
    async def test_github_callback_returning_user_is_updated(
        self, client, mock_github_profile, github_user, db
    ):
        """
        Test that a returning GitHub user has their username, email and avatar URL updated on login.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param github_user: GitHub user fixture
        :param db: database session fixture
        """
        mock_github_profile(login="renamed-github-user", email=None, avatar_url=None)

        client.get(f"{self.url}/github/callback")

        await UserRepository(db).refresh(github_user)
        assert (github_user.username, github_user.email_address, github_user.avatar_url) == (
            "renamed-github-user",
            None,
            None,
        )

    @pytest.mark.asyncio
    async def test_github_callback_returning_user_is_not_duplicated(
        self, client, mock_github_profile, github_user, db
    ):
        """
        Test that no new user is created when a returning GitHub user logs in.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param github_user: GitHub user fixture
        :param db: database session fixture
        """
        mock_github_profile(login=github_user.username)
        user_count = len(await UserRepository(db).all())

        client.get(f"{self.url}/github/callback")

        assert len(await UserRepository(db).all()) == user_count

    @pytest.mark.asyncio
    async def test_github_callback_inactive_user_returns_401(
        self, client, mock_github_profile, inactive_github_user
    ):
        """
        Test that no session is issued when an inactive GitHub user logs in.
        :param client: FastAPI test client
        :param mock_github_profile: function mocking the GitHub profile
        :param inactive_github_user: inactive GitHub user fixture
        """
        mock_github_profile(id="222222", login=inactive_github_user.username)

        response = client.get(f"{self.url}/github/callback")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "farmhand_user" not in response.cookies

    @staticmethod
    async def get_new_github_user(db):
        """
        Get the user created for the new GitHub id.
        :param db: database session fixture
        :return: (User) the user linked to the new GitHub id.
        """
        identity = await UserIdentityRepository(db).get_by_provider_user_id(
            IdentityProvider.GITHUB, NEW_GITHUB_ID
        )
        return await UserRepository(db).get_by_id(identity.user_id)

    def test_logout_of_service(self, client, session):
        """
        Test logging out of the service and assert a 204 is returned.
        :param client: FastAPI client
        """

        # Log out of the service, and delete the JWT token.
        response = client.post(url=f"{self.url}/logout")
        assert response.status_code == status.HTTP_204_NO_CONTENT
