"""
Module for testing the Farmhand Security class.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from src.api.core.config import settings
from src.api.core.security import Security


class TestSecurity:
    def test_decode_jwt_returns_the_user_of_the_access_token(self, unit_test_user):
        """
        Test that an access token decodes back into the claims of its user.
        :param unit_test_user: the unit test user fixture
        """
        decoded_payload = Security.decode_jwt(Security.create_access_token(unit_test_user.id))

        assert decoded_payload.sub == unit_test_user.id

    def test_decode_jwt_raises_when_the_token_has_expired(self, mocker, unit_test_user):
        """
        Test that an expired access token raises an ExpiredSignatureError.
        :param mocker: pytest mocker
        :param unit_test_user: the unit test user fixture
        """
        mocker.patch.object(settings, "JWT_ACCESS_TOKEN_LIFETIME", timedelta(seconds=-1))
        expired_token = Security.create_access_token(unit_test_user.id)

        with pytest.raises(jwt.ExpiredSignatureError):
            Security.decode_jwt(expired_token)

    @pytest.mark.parametrize(
        "setting, value",
        [
            ("JWT_ISSUER", "another-issuer"),
            ("JWT_AUDIENCE", "another-audience"),
            ("JWT_SECRET_KEY", "another-secret-key-0123456789abcdef0123"),
            ("JWT_ALGORITHM", "HS512"),
        ],
    )
    def test_decode_jwt_raises_when_a_setting_differs_from_token_creation(
        self, mocker, unit_test_user, setting, value
    ):
        """
        Test that a token is refused when a JWT setting changes after the token was created.
        :param mocker: pytest mocker
        :param unit_test_user: the unit test user fixture
        :param setting: (str) the JWT setting to change
        :param value: (str) the new value of the setting
        """
        token = Security.create_access_token(unit_test_user.id)
        mocker.patch.object(settings, setting, value)

        with pytest.raises(jwt.InvalidTokenError):
            Security.decode_jwt(token)

    @pytest.mark.parametrize(
        "claims",
        [{"id": 123456, "auth_type": "github"}, {"id": str(uuid4()), "auth_type": "default"}],
    )
    def test_decode_jwt_raises_when_claims_are_missing(self, claims):
        """
        Test that decoding raises an InvalidTokenError when the token has no 'sub' claim.
        :param claims: (dict) the claims to encode, which don't include the required ones
        """
        now = datetime.now(UTC)
        payload = {**claims, "exp": now + timedelta(minutes=5), "iat": now}
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

        with pytest.raises(jwt.InvalidTokenError):
            Security.decode_jwt(token)

    def test_decode_jwt_raises_when_the_token_is_malformed(self):
        """
        Test that a malformed token raises an InvalidTokenError.
        """
        with pytest.raises(jwt.InvalidTokenError):
            Security.decode_jwt("invalid.jwt.token")
