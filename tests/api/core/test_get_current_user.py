"""
Module for testing authenticating requests with an access token in the Authorization header.
"""

import base64
import json
from uuid import uuid4

import pytest
from fastapi import status

from src.api.core.config import settings


class TestGetCurrentUser:
    url = f"{settings.API_V1_STR}/users/me"

    def test_valid_token_returns_the_user(self, auth_client, password_user, forge_token):
        """
        Test that a correctly signed access token authenticates its user.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param forge_token: function signing an access token with the given claims
        """
        headers = {"Authorization": f"Bearer {forge_token(password_user)}"}

        response = auth_client.get(self.url, headers=headers)

        assert response.json()["username"] == password_user.username

    def test_missing_header_returns_401(self, auth_client):
        """
        Test that a request with no Authorization header is refused.
        :param auth_client: a signed out test client
        """
        assert auth_client.get(self.url).status_code == status.HTTP_401_UNAUTHORIZED

    def test_non_bearer_header_returns_401(self, auth_client):
        """
        Test that an Authorization header using another scheme is refused.
        :param auth_client: a signed out test client
        """
        response = auth_client.get(self.url, headers={"Authorization": "Basic dXNlcjpwYXNz"})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_access_token_in_the_old_cookie_returns_401(
        self, auth_client, password_user, forge_token
    ):
        """
        Test that an access token sent in the old farmhand_user cookie is no longer accepted.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param forge_token: function signing an access token with the given claims
        """
        auth_client.cookies.set("farmhand_user", forge_token(password_user))

        assert auth_client.get(self.url).status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.parametrize(
        "claims",
        [
            {"exp": 1},
            {"iss": "another-issuer"},
            {"aud": "another-audience"},
            *({claim: None} for claim in ("sub", "iss", "aud", "iat", "exp", "jti")),
        ],
        ids=lambda claims: "-".join(f"{name}={value}" for name, value in claims.items()),
    )
    def test_invalid_claims_return_401(self, auth_client, password_user, forge_token, claims):
        """
        Test that an expired token, a wrong issuer or audience, or a missing claim is refused.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param forge_token: function signing an access token with the given claims
        :param claims: (dict) claims to change, where None removes the claim
        """
        headers = {"Authorization": f"Bearer {forge_token(password_user, **claims)}"}

        assert auth_client.get(self.url, headers=headers).status_code == 401

    @pytest.mark.parametrize(
        "forge_options",
        [{"key": "a-different-signing-key-0123456789abcdef"}, {"algorithm": "HS512"}],
        ids=["wrong-key", "wrong-algorithm"],
    )
    def test_token_not_signed_as_expected_returns_401(
        self, auth_client, password_user, forge_token, forge_options
    ):
        """
        Test that a token signed with another key, or another algorithm, is refused.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param forge_token: function signing an access token with the given claims
        :param forge_options: (dict) the signing key or algorithm to forge the token with
        """
        headers = {"Authorization": f"Bearer {forge_token(password_user, **forge_options)}"}

        assert auth_client.get(self.url, headers=headers).status_code == 401

    def test_tampered_payload_returns_401(self, auth_client, password_user, forge_token):
        """
        Test that a token whose payload was changed after signing is refused.
        :param auth_client: a signed out test client
        :param password_user: the password user fixture
        :param forge_token: function signing an access token with the given claims
        """
        header, payload, signature = forge_token(password_user).split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        claims["sub"] = str(uuid4())
        tampered = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
        headers = {"Authorization": f"Bearer {header}.{tampered}.{signature}"}

        assert auth_client.get(self.url, headers=headers).status_code == 401

    @pytest.mark.parametrize("user_fixture", ["inactive_user", "deleted_user"])
    def test_inactive_or_deleted_user_returns_401(
        self, auth_client, request, forge_token, user_fixture
    ):
        """
        Test that a valid token is refused when its user is inactive or no longer exists.
        :param auth_client: a signed out test client
        :param request: pytest request, used to get the user fixture
        :param forge_token: function signing an access token with the given claims
        :param user_fixture: (str) name of the user fixture the token is for
        """
        user = request.getfixturevalue(user_fixture)
        headers = {"Authorization": f"Bearer {forge_token(user)}"}

        assert auth_client.get(self.url, headers=headers).status_code == 401
