"""
Python module containing an auth service for starting, refreshing, and ending login sessions.
"""

from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import IdentityProvider
from src.api.core.config import settings
from src.api.core.db.models import RefreshToken, User
from src.api.core.logger import logger
from src.api.core.repositories import RefreshTokenRepository, UserRepository
from src.api.core.security import Security
from src.api.services.auth.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
    InvalidRedirectUriError,
    InvalidRefreshTokenError,
)
from src.api.services.auth.issued_tokens import IssuedTokens
from src.api.services.providers import get_provider
from src.api.services.user_service import UserService


class AuthService:
    """
    Python class for the Auth Service, which logs users in and rotates their refresh tokens.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.user_repository = UserRepository(db)
        self.token_repository = RefreshTokenRepository(db)
        self.user_service = UserService(db)

    async def login(self, username: str, password: str) -> IssuedTokens:
        """
        Start a session for an active password account with a matching password.

        :param username: (str) username of the password account
        :param password: (str) plaintext password
        :return: (IssuedTokens) the access token and refresh token of the new session
        :raises InvalidCredentialsError: if the account is missing, inactive, or the password is bad
        """
        user = await self.user_repository.get_password_user(username)

        if not self._can_log_in(user, password):
            raise InvalidCredentialsError

        return await self.start_session(user)

    async def login_with_provider(
        self, provider: IdentityProvider, code: str, code_verifier: str, redirect_uri: str
    ) -> IssuedTokens:
        """
        Start a session for a user who signed in with a provider, creating them on the first login.

        :param provider: (IdentityProvider) the provider the user signed in with
        :param code: (str) the authorisation code from the provider's callback
        :param code_verifier: (str) the PKCE verifier of the login
        :param redirect_uri: (str) the redirect URI used in the authorisation request
        :return: (IssuedTokens) the access token and refresh token of the new session
        """
        if not self._is_allowed_redirect_uri(provider, redirect_uri):
            logger.warning("[Auth Service]: rejected a redirect URI for %s", provider)
            raise InvalidRedirectUriError

        profile = await get_provider(provider).get_profile(code, code_verifier, redirect_uri)
        if profile is None:
            raise InvalidCredentialsError

        user = await self.user_service.get_or_create_user(provider, profile)

        if not user.is_active:
            raise InactiveUserError

        return await self.start_session(user)

    async def start_session(self, user: User) -> IssuedTokens:
        """
        Start a new session for a user who has proved who they are.

        :param user: (User) the active user to start the session for
        :return: (IssuedTokens) the access token and refresh token of the new session
        """
        now = datetime.now(UTC)
        await self.token_repository.delete_expired(user.id, now)
        tokens = await self._issue_tokens(user.id, uuid4(), now + settings.REFRESH_SESSION_LIFETIME)
        await self.token_repository.save()
        logger.info("[Auth Service]: started a session for user %s", user.id)
        return tokens

    async def refresh(self, refresh_token: str) -> IssuedTokens:
        """
        Exchange a refresh token for new tokens in the same session.

        :param refresh_token: (str) the refresh token sent by the client
        :return: (IssuedTokens) the new access token and refresh token
        """
        now = datetime.now(UTC)
        token = await self.token_repository.get_by_hash(Security.hash_refresh_token(refresh_token))

        if token is None:
            raise InvalidRefreshTokenError

        if await self.token_repository.session_has_revoked_token(token.session_id):
            raise InvalidRefreshTokenError

        if token.expires_at <= now:
            raise InvalidRefreshTokenError

        user = await self.user_repository.get_by_id(token.user_id)
        if user is None or not user.is_active:
            raise InvalidRefreshTokenError

        if not await self._claim(token, now):
            await self.token_repository.save()
            raise InvalidRefreshTokenError

        tokens = await self._issue_tokens(user.id, token.session_id, token.session_expires_at)
        await self.token_repository.save()
        return tokens

    async def logout(self, refresh_token: str | None) -> None:
        """
        Revoke the session of a refresh token, if it is known.

        :param refresh_token: (str | None) the refresh token sent by the client
        """
        if not refresh_token:
            return

        token = await self.token_repository.get_by_hash(Security.hash_refresh_token(refresh_token))
        if token is None:
            return

        await self.token_repository.revoke_session(token.session_id, datetime.now(UTC))
        await self.token_repository.save()
        logger.info(
            "[Auth Service]: user %s logged out of session %s", token.user_id, token.session_id
        )

    async def _claim(self, token: RefreshToken, now: datetime) -> bool:
        """
        Claim a token for one exchange or revoke its session if reused after the grace period.

        The revoke is saved here so it survives the caller's 401.

        :param token: (RefreshToken) the token being exchanged
        :param now: (datetime) the current time
        :return: (bool) if the token can be exchanged.
        """
        if await self.token_repository.mark_used(token.id, now):
            return True

        # Another request marked the token first, so reread it.
        await self.token_repository.refresh(token)

        if token.revoked_at is not None or token.used_at is None:
            return False

        if now - token.used_at <= settings.REFRESH_TOKEN_GRACE_PERIOD:
            return True

        logger.warning(
            "[Auth Service]: refresh token reused, revoking session %s", token.session_id
        )
        await self.token_repository.revoke_session(token.session_id, now)
        return False

    async def _issue_tokens(
        self, user_id: UUID, session_id: UUID, session_expires_at: datetime
    ) -> IssuedTokens:
        """
        Create an access token and a refresh token, adding the refresh token without committing.

        :param user_id: (UUID) the user the tokens are for
        :param session_id: (UUID) the session the refresh token belongs to
        :param session_expires_at: (datetime) when the session ends, which caps the token's expiry
        :return: (IssuedTokens) the new tokens
        """
        now = datetime.now(UTC)
        refresh_token = Security.generate_refresh_token()
        expires_at = min(now + settings.REFRESH_TOKEN_LIFETIME, session_expires_at)

        await self.token_repository.add(
            RefreshToken(
                user_id=user_id,
                session_id=session_id,
                token_hash=Security.hash_refresh_token(refresh_token),
                expires_at=expires_at,
                session_expires_at=session_expires_at,
            )
        )

        return IssuedTokens(
            access_token=Security.create_access_token(user_id),
            expires_in=int(settings.JWT_ACCESS_TOKEN_LIFETIME.total_seconds()),
            refresh_token=refresh_token,
            refresh_expires_at=expires_at,
        )

    @staticmethod
    def _can_log_in(user: User | None, password: str) -> bool:
        """
        Check a user is active and the password matches.

        :param user: (User | None) the password account found for the username
        :param password: (str) plaintext password
        :return: (bool) if the user can log in.
        """
        if user is None or not user.is_active:
            return False
        return Security.verify_password(password, user.password)

    @staticmethod
    def _is_allowed_redirect_uri(provider: IdentityProvider, redirect_uri: str) -> bool:
        """
        Check a redirect URI is on the allowlist and is the provider's callback page.

        :param provider: (IdentityProvider) the provider the redirect URI was sent for
        :param redirect_uri: (str) the redirect URI used in the authorisation request
        :return: (bool) if the redirect URI can be used.
        """
        if redirect_uri not in settings.ALLOWED_REDIRECT_URIS:
            return False
        return urlsplit(redirect_uri).path.endswith(f"/auth/callback/{provider}")
