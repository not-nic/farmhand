"""
Unit Tests for the User API Routes.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import UserRepository


class TestUserRoutes:
    url = f"{settings.API_V1_STR}/users"

    @pytest.fixture
    async def new_user_payload(self, db):
        """
        Fixture for a create user request body, removing the user it creates after the test.
        :param db: database session fixture.
        :return: (dict) the create user request body.
        """
        payload = {
            "username": "new-testing-user",
            "email_address": "new-user@mail.com",
            "password": "new-testing-password",
            "name": "new-user",
        }
        yield payload

        user_repository = UserRepository(db)
        for created_user in await user_repository.all():
            if created_user.name == payload["name"]:
                await user_repository.delete(created_user)

    @pytest.mark.parametrize(
        "user_fixture, expected_status",
        [
            (None, status.HTTP_401_UNAUTHORIZED),
            ("unit_test_user", status.HTTP_403_FORBIDDEN),
            ("github_user_named_like_service_user", status.HTTP_403_FORBIDDEN),
        ],
    )
    def test_create_user_rejects_anyone_but_the_service_user(
        self, client_for_user, request, new_user_payload, user_fixture, expected_status
    ):
        """
        Test that creating a user returns 401 when signed out and 403 when signed in as a user who isn't the service user, including a GitHub user sharing its username.
        :param client_for_user: function building a test client signed in as a user
        :param request: pytest request, used to get the user fixture
        :param new_user_payload: create user request body fixture
        :param user_fixture: (str | None) name of the user fixture to sign in as, or None to be signed out
        :param expected_status: (int) the expected response status
        """
        user = request.getfixturevalue(user_fixture) if user_fixture else None

        response = client_for_user(user).post(self.url, json=new_user_payload)

        assert response.status_code == expected_status

    def test_create_user_as_the_service_user(self, client_for_user, service_user, new_user_payload):
        """
        Test that a user is created when the service user creates one.
        :param client_for_user: function building a test client signed in as a user
        :param service_user: the service user fixture
        :param new_user_payload: create user request body fixture
        """
        response = client_for_user(service_user).post(self.url, json=new_user_payload)

        assert response.status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize("user_fixture", ["inactive_user", "deleted_user"])
    def test_get_user_info_rejects_unusable_user(self, client_for_user, request, user_fixture):
        """
        Test that the same 401 is returned when the token belongs to an inactive user or one that no longer exists.
        :param client_for_user: function building a test client signed in as a user
        :param request: pytest request, used to get the user fixture
        :param user_fixture: (str) name of the user fixture to sign in as
        """
        user = request.getfixturevalue(user_fixture)

        response = client_for_user(user).get(f"{self.url}/me")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json() == {"detail": "Could not validate credentials"}

    def test_create_user_with_a_taken_username_returns_400(
        self, client_for_user, service_user, unit_test_user, new_user_payload
    ):
        """
        Test that creating a user returns 400 when their username matches another password account.
        :param client_for_user: function building a test client signed in as a user
        :param service_user: the service user fixture
        :param unit_test_user: the unit test user fixture, a password account with the username
        :param new_user_payload: create user request body fixture
        """
        new_user_payload["username"] = unit_test_user.username

        response = client_for_user(service_user).post(self.url, json=new_user_payload)

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_create_user_can_share_a_github_users_username(
        self, client_for_user, service_user, github_user, new_user_payload
    ):
        """
        Test that a password account is created when their username is only held by a GitHub user.
        :param client_for_user: function building a test client signed in as a user
        :param service_user: the service user fixture
        :param github_user: GitHub user fixture, who holds the username
        :param new_user_payload: create user request body fixture
        """
        new_user_payload["username"] = github_user.username

        response = client_for_user(service_user).post(self.url, json=new_user_payload)

        assert response.status_code == status.HTTP_201_CREATED

    def test_create_user_can_share_an_email(
        self, client_for_user, service_user, unit_test_user, new_user_payload
    ):
        """
        Test that a user is created when their email matches another user's email.
        :param client_for_user: function building a test client signed in as a user
        :param service_user: the service user fixture
        :param unit_test_user: the unit test user fixture, whose email is shared
        :param new_user_payload: create user request body fixture
        """
        new_user_payload["email_address"] = unit_test_user.email_address

        response = client_for_user(service_user).post(self.url, json=new_user_payload)

        assert response.status_code == status.HTTP_201_CREATED

    def test_create_user_returns_message(self, client_for_user, service_user, new_user_payload):
        """
        Test that the response body is the account created message.
        :param client_for_user: function building a test client signed in as a user
        :param service_user: the service user fixture
        :param new_user_payload: create user request body fixture
        """
        response = client_for_user(service_user).post(self.url, json=new_user_payload)

        assert response.json() == {"message": "Account created successfully"}

    def test_get_user_info_returns_avatar_url(self, client_for_user, github_user):
        """
        Test that the current user's avatar URL is returned for a user with one.
        :param client_for_user: function building a test client signed in as a user
        :param github_user: GitHub user fixture
        """
        response = client_for_user(github_user).get(f"{self.url}/me")

        assert response.json()["avatar_url"] == github_user.avatar_url

    def test_get_user_info_returns_the_response_keys(self, client_for_user, unit_test_user):
        """
        Test that the current user response contains only the expected keys.
        :param client_for_user: function building a test client signed in as a user
        :param unit_test_user: the unit test user fixture
        """
        response = client_for_user(unit_test_user).get(f"{self.url}/me")

        assert set(response.json()) == {"email", "username", "name", "avatar_url", "created_at"}

    @pytest.mark.parametrize(
        "claims",
        [{"id": 123456, "auth_type": "github"}, {"id": str(uuid4()), "auth_type": "default"}],
    )
    def test_get_user_info_rejects_old_format_token(self, client_for_user, claims):
        """
        Test that a 401 is returned when the token has the old claims, with an integer GitHub id or no 'sub'.
        :param client_for_user: function building a test client signed in as a user
        :param claims: (dict) the old format claims to encode
        """
        now = datetime.now(UTC)
        payload = {**claims, "exp": now + timedelta(minutes=5), "iat": now}
        user_client = client_for_user(None)
        user_client.cookies["farmhand_user"] = jwt.encode(
            payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
        )

        response = user_client.get(f"{self.url}/me")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
