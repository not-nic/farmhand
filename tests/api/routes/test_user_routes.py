"""
Unit Tests for the User API Routes.
"""

from uuid import uuid4

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.security import Security


class TestUserRoutes:
    url = f"{settings.API_V1_STR}/users"

    @pytest.fixture
    def new_user_payload(self) -> dict:
        """
        Fixture for a create user request body with a username no other test uses.
        :return: (dict) the create user request body.
        """
        return {
            "username": f"new-user-{uuid4().hex}",
            "email_address": "new-user@mail.com",
            "password": "new-testing-password",
            "name": "new-user",
        }

    @pytest.fixture
    def service_headers(self, service_user) -> dict:
        """
        Fixture for the Authorization header of the service user.
        :param service_user: the service user fixture
        :return: (dict) the headers with the service user's access token.
        """
        return {"Authorization": f"Bearer {Security.create_access_token(service_user.id)}"}

    def test_create_user_as_the_service_user(self, auth_client, service_headers, new_user_payload):
        """
        Test that a user is created when the service user creates one.
        :param auth_client: a signed out test client
        :param service_headers: the service user's Authorization header
        :param new_user_payload: create user request body fixture
        """
        response = auth_client.post(self.url, json=new_user_payload, headers=service_headers)

        assert response.status_code == status.HTTP_201_CREATED

    def test_create_user_without_a_token_returns_401(self, auth_client, new_user_payload):
        """
        Test that creating a user returns 401 when signed out.
        :param auth_client: a signed out test client
        :param new_user_payload: create user request body fixture
        """
        response = auth_client.post(self.url, json=new_user_payload)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_create_user_rejects_a_user_who_is_not_the_service_user(
        self, auth_client, unit_test_user, new_user_payload
    ):
        """
        Test that creating a user returns 403 for a user who isn't the service user.
        :param auth_client: a signed out test client
        :param unit_test_user: the unit test user fixture
        :param new_user_payload: create user request body fixture
        """
        token = Security.create_access_token(unit_test_user.id)

        response = auth_client.post(
            self.url, json=new_user_payload, headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_create_user_rejects_a_provider_user_with_the_service_username(
        self, auth_client, provider_user, new_user_payload, mocker
    ):
        """
        Test that a user with no password is refused even when their username is the service user's.
        :param auth_client: a signed out test client
        :param provider_user: the provider user fixture, who has no password
        :param new_user_payload: create user request body fixture
        :param mocker: pytest mocker
        """
        mocker.patch.object(settings, "SERVICE_USER_USERNAME", provider_user.username)
        token = Security.create_access_token(provider_user.id)

        response = auth_client.post(
            self.url, json=new_user_payload, headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.parametrize(
        "owner_fixture, field, expected_status",
        [
            ("unit_test_user", "username", status.HTTP_400_BAD_REQUEST),
            ("provider_user", "username", status.HTTP_201_CREATED),
            ("unit_test_user", "email_address", status.HTTP_201_CREATED),
        ],
    )
    def test_create_user_with_details_another_user_holds(
        self,
        auth_client,
        service_headers,
        new_user_payload,
        request,
        owner_fixture,
        field,
        expected_status,
    ):
        """
        Test that only a username held by another password account is refused when creating a user.
        :param auth_client: a signed out test client
        :param service_headers: the service user's Authorization header
        :param new_user_payload: create user request body fixture
        :param request: pytest request, used to get the owner fixture
        :param owner_fixture: (str) name of the fixture for the user who holds the detail
        :param field: (str) the field to copy from the owner
        :param expected_status: (int) the expected response status
        """
        owner = request.getfixturevalue(owner_fixture)
        new_user_payload[field] = getattr(owner, field)

        response = auth_client.post(self.url, json=new_user_payload, headers=service_headers)

        assert response.status_code == expected_status

    def test_get_user_info_returns_the_current_user(self, auth_client, provider_user):
        """
        Test that the current user's username and avatar URL are returned.
        :param auth_client: a signed out test client
        :param provider_user: the provider user fixture
        """
        token = Security.create_access_token(provider_user.id)

        response = auth_client.get(f"{self.url}/me", headers={"Authorization": f"Bearer {token}"})

        assert (response.json()["username"], response.json()["avatar_url"]) == (
            provider_user.username,
            provider_user.avatar_url,
        )

    def test_get_user_info_without_a_token_returns_401(self, auth_client):
        """
        Test that a 401 is returned when there is no Authorization header.
        :param auth_client: a signed out test client
        """
        assert auth_client.get(f"{self.url}/me").status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_user_info_for_an_inactive_user_returns_401(self, auth_client, inactive_user):
        """
        Test that a 401 is returned when the token's user is inactive.
        :param auth_client: a signed out test client
        :param inactive_user: the inactive user fixture
        """
        token = Security.create_access_token(inactive_user.id)

        response = auth_client.get(f"{self.url}/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_user_info_for_an_unknown_user_returns_401(self, auth_client, db):
        """
        Test that a 401 is returned when the token's user doesn't exist.
        :param auth_client: a signed out test client
        :param db: database session fixture, ensuring the tables exist
        """
        token = Security.create_access_token(uuid4())

        response = auth_client.get(f"{self.url}/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
