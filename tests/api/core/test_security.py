"""
Module for testing the Farmhand Security class.
"""

import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from src.api.core.config import settings
from src.api.core.schema.users import TokenModel
from src.api.core.security import Security


class TestSecurity:
    def test_security_encode_and_decode_jwt(self):
        """
        Test that a valid TokenModel is correctly encoded into a JWT token
        and correctly decoded into a JWT token.
        """
        token_payload = TokenModel(
            sub=uuid4(),
            exp=datetime.now(UTC) + settings.JWT_TOKEN_EXPIRATION_TIME,
            iat=datetime.now(UTC),
        )

        encoded_token = Security.encode_jwt(token_payload)
        decoded_payload = Security.decode_jwt(encoded_token)

        assert decoded_payload.sub == token_payload.sub
        assert decoded_payload.expires_at is not None
        assert decoded_payload.issued_at is not None

    def test_encode_jwt_failure_invalid_payload(self):
        """
        Test that encoding fails when an invalid payload is provided.
        """
        with pytest.raises(AttributeError):
            Security.encode_jwt(None)

    def test_decode_jwt_raises_expired_signature_error(self):
        """
        Test that when given an expired token the Security.decode_jwt raises
        a ExpiredSignatureError exception.
        """

        token = TokenModel(
            sub=uuid4(),
            exp=datetime.now(UTC) + timedelta(milliseconds=5),
            iat=datetime.now(UTC),
        )

        with pytest.raises(jwt.ExpiredSignatureError):
            expired_token = Security.encode_jwt(token)
            time.sleep(0.05)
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
