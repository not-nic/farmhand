"""
Python module containing the Discord identity provider.

see: https://docs.discord.com/developers/topics/oauth2
"""

from httpx2 import AsyncClient, codes
from pydantic import ValidationError

from src.api.constants import DiscordTokenErrors, IdentityProvider
from src.api.core.config import settings
from src.api.core.logger import logger
from src.api.core.schema.users import (
    DiscordTokenError,
    DiscordTokenResponse,
    DiscordUserResponse,
    ProviderProfile,
)
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from src.api.services.providers.base_provider import OAuthProvider


class DiscordProvider(OAuthProvider):
    """
    Discord, which reports token errors with a non-200 status.
    """

    provider = IdentityProvider.DISCORD

    TOKEN_URL = "https://discord.com/api/oauth2/token"
    USER_URL = "https://discord.com/api/v10/users/@me"
    AVATAR_URL = "https://cdn.discordapp.com/avatars"
    ANIMATED_AVATAR_PREFIX = "a_"

    async def get_profile(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> ProviderProfile | None:
        """
        Exchange an authorization code for the profile of the Discord user who signed in.

        :param code: (str) the authorization code from Discord's callback
        :param code_verifier: (str) the PKCE verifier for the authorization request
        :param redirect_uri: (str) the redirect URI used in the authorization request
        :return: (ProviderProfile | None) the normalised profile, or None if the code is refused
        :raises ServiceUnavailableError: if Discord is unconfigured, unreachable or unusable.
        """
        if not (settings.DISCORD_CLIENT_ID and settings.DISCORD_CLIENT_SECRET):
            logger.error("[Discord Provider]: the Discord client credentials are not set")
            raise ServiceUnavailableError("Discord sign in is not configured")

        async with self._client() as client:
            access_token = await self._exchange_code(client, code, code_verifier, redirect_uri)
            if access_token is None:
                return None

            user = await self._send(
                client,
                DiscordUserResponse,
                "GET",
                self.USER_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )

        try:
            return ProviderProfile(
                provider_user_id=user.id,
                username=user.username,
                name=user.global_name or user.username,
                email=user.email if user.verified else None,
                avatar_url=self._avatar_url(user),
            )
        except ValidationError:
            logger.warning("[Discord Provider]: profile could not be stored")
            raise ServiceUnavailableError("The Discord profile could not be stored") from None

    async def _exchange_code(
        self, client: AsyncClient, code: str, code_verifier: str, redirect_uri: str
    ) -> str | None:
        """
        Exchange the authorization code for an access token.

        :param client: (AsyncClient) the client to send the request with
        :param code: (str) the authorization code
        :param code_verifier: (str) the PKCE verifier
        :param redirect_uri: (str) the redirect URI used in the authorization request
        :return: (str | None) the Discord access token, or None if Discord refuses the code
        :raises ServiceUnavailableError: if the response is unusable or the app is misconfigured.
        """
        response = await self._request(
            client,
            "POST",
            self.TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "client_id": settings.DISCORD_CLIENT_ID,
                "client_secret": settings.DISCORD_CLIENT_SECRET,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
        )

        if response.status_code == codes.BAD_REQUEST and self._is_refused_code(response.content):
            return None

        return self._validate(response, DiscordTokenResponse).access_token

    @staticmethod
    def _is_refused_code(body: bytes) -> bool:
        """
        Check an error body says the authorization code was refused.

        :param body: (bytes) the body of the token response
        :return: (bool) True if the error is invalid_grant, False for any other body.
        """
        try:
            error = DiscordTokenError.model_validate_json(body).error
        except ValidationError:
            return False
        return error == DiscordTokenErrors.INVALID_GRANT

    def _avatar_url(self, user: DiscordUserResponse) -> str | None:
        """
        Build the CDN URL of a user's avatar, as a GIF when the hash is animated.

        :param user: (DiscordUserResponse) the Discord user
        :return: (str | None) the avatar URL, or None if the user has no avatar.
        """
        if user.avatar is None:
            return None
        extension = "gif" if user.avatar.startswith(self.ANIMATED_AVATAR_PREFIX) else "png"
        return f"{self.AVATAR_URL}/{user.id}/{user.avatar}.{extension}"
