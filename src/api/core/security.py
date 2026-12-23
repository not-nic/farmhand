"""
Security module for JWT encoding / decoding, refresh tokens and password hashing.
"""

import hashlib
import secrets
from datetime import UTC, datetime
from uuid import UUID, uuid7

import bcrypt
import jwt
from pydantic import ValidationError

from src.api.core.config import settings
from src.api.core.schema.users import TokenModel


class Security:
    """
    Class for security functions such as password hashing and comparison.
    """

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verify the password hash of an incoming login.
        :param plain_password: Plaintext password sent in request
        :param hashed_password: hashed password stored in DB
        :return: boolean if the password matches hash.
        """
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

    @staticmethod
    def get_password_hash(password: str) -> str:
        """
        Create a hash for a plaintext password.
        :param password: Plaintext password
        :return: hashed password
        """
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def create_access_token(user_id: UUID) -> str:
        """
        Create a signed access token for a user.

        :param user_id: (UUID) the user the token is for
        :return: (str) the encoded JWT
        """
        now = datetime.now(UTC)
        payload = TokenModel(
            sub=user_id,
            iss=settings.JWT_ISSUER,
            aud=settings.JWT_AUDIENCE,
            iat=now,
            exp=now + settings.JWT_ACCESS_TOKEN_LIFETIME,
            jti=str(uuid7()),
        )
        return Security.encode_jwt(payload)

    @staticmethod
    def encode_jwt(payload: TokenModel) -> str:
        """
        Encode a JWT token with a TokenModel payload.
        :param payload: (TokenModel) of the data to encode
        :return: (str) JWT token of encoded data.
        """
        return jwt.encode(
            payload=payload.model_dump(mode="json", by_alias=True),
            key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )

    @staticmethod
    def decode_jwt(token: str) -> TokenModel:
        """
        Decode a JWT access token back into a TokenModel, requiring every claim.

        :param token: (str) Encoded JWT token.
        :return: (TokenModel) of the decoded JWT data.
        :raises jwt.InvalidTokenError: if the token is invalid, or its claims are invalid.
        """
        try:
            payload = jwt.decode(
                token,
                settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
                issuer=settings.JWT_ISSUER,
                audience=settings.JWT_AUDIENCE,
                options={"require": ["sub", "iss", "aud", "iat", "exp", "jti"]},
            )
            return TokenModel(**payload)
        except jwt.InvalidTokenError:
            raise
        except ValidationError as error:
            raise jwt.InvalidTokenError("Token claims are not valid") from error

    @staticmethod
    def generate_refresh_token() -> str:
        """
        Generate a random URL safe refresh token.

        :return: (str) the refresh token
        """
        return secrets.token_urlsafe(32)

    @staticmethod
    def hash_refresh_token(token: str) -> str:
        """
        Hash a refresh token with SHA-256.

        :param token: (str) the refresh token
        :return: (str) the hex digest of the token
        """
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
