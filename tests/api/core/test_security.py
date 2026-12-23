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
    def test_security_encode_and_decode_jwt(self, password_user):
        """
        Test that an access token is correctly created and decoded back into the claims of its user.
        :param password_user: the password user fixture
        """
        decoded_payload = Security.decode_jwt(Security.create_access_token(password_user.id))

        assert decoded_payload.sub == password_user.id

    def test_encode_jwt_failure_invalid_payload(self):
        """
        Test that encoding fails when an invalid payload is provided.
        """
        with pytest.raises(AttributeError):
            Security.encode_jwt(None)

    def test_decode_jwt_raises_expired_signature_error(self, mocker, password_user):
        """
        Test that when given an expired token the Security.decode_jwt raises
        a ExpiredSignatureError exception.
        :param mocker: pytest mocker
        :param password_user: the password user fixture
        """
        mocker.patch.object(settings, "JWT_ACCESS_TOKEN_LIFETIME", timedelta(seconds=-1))
        expired_token = Security.create_access_token(password_user.id)

        with pytest.raises(jwt.ExpiredSignatureError):
            Security.decode_jwt(expired_token)

    def test_decode_jwt_raises_invalid_token_error(self):
        """
        Test that when given an invalid token the Security.decode_jwt raises
        a InvalidTokenError exception.
        """
        with pytest.raises(jwt.InvalidTokenError):
            Security.decode_jwt("invalid.jwt.token")

    @pytest.mark.parametrize(
        "claims",
        [{"id": 123456, "auth_type": "github"}, {"id": str(uuid4()), "auth_type": "default"}],
    )
    def test_decode_jwt_rejects_old_format_claims(self, claims):
        """
        Test that Security.decode_jwt raises an InvalidTokenError when the token has no 'sub' claim.
        :param claims: (dict) the old format claims to encode
        """
        now = datetime.now(UTC)
        payload = {**claims, "exp": now + timedelta(minutes=5), "iat": now}
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

        with pytest.raises(jwt.InvalidTokenError):
            Security.decode_jwt(token)
