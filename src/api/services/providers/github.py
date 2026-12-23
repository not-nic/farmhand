"""
Python module containing the GitHub identity provider.

see: https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps
"""

from httpx2 import AsyncClient
from pydantic import ValidationError

from src.api.constants import GithubAppErrors, IdentityProvider
from src.api.core.config import settings
from src.api.core.logger import logger
from src.api.core.schema.users import (
    GithubEmails,
    GithubTokenResponse,
    GithubUserResponse,
    ProviderProfile,
)
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from src.api.services.providers.base_provider import OAuthProvider


class GithubProvider(OAuthProvider):
    """
    GitHub, which reports token errors in a 200 response.
    """

    provider = IdentityProvider.GITHUB

    TOKEN_URL = "https://github.com/login/oauth/access_token"
    USER_URL = "https://api.github.com/user"
    EMAILS_URL = "https://api.github.com/user/emails"

    async def get_profile(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> ProviderProfile | None:
        """
        Exchange an authorization code for the profile of the GitHub user who signed in.

        :param code: (str) the authorization code from GitHub's callback
        :param code_verifier: (str) the PKCE verifier for the authorization request
        :param redirect_uri: (str) the redirect URI used in the authorization request
        :return: (ProviderProfile | None) the normalised profile, or None if the code is refused
        :raises ServiceUnavailableError: if GitHub is unreachable or sends something unusable.
        """
        async with self._client() as client:
            access_token = await self._exchange_code(client, code, code_verifier, redirect_uri)
            if access_token is None:
                return None

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            user = await self._send(
                client, GithubUserResponse, "GET", self.USER_URL, headers=headers
            )
            emails = await self._send(client, GithubEmails, "GET", self.EMAILS_URL, headers=headers)

        try:
            return ProviderProfile(
                provider_user_id=str(user.id),
                username=user.login,
                name=user.name or user.login,
                email=self._primary_verified_email(emails),
                avatar_url=user.avatar_url,
            )
        except ValidationError:
            logger.warning("[GitHub Provider]: profile could not be stored")
            raise ServiceUnavailableError("The GitHub profile could not be stored") from None

    async def _exchange_code(
        self, client: AsyncClient, code: str, code_verifier: str, redirect_uri: str
    ) -> str | None:
        """
        Exchange the authorization code for an access token.

        :param client: (AsyncClient) the client to send the request with
        :param code: (str) the authorization code
        :param code_verifier: (str) the PKCE verifier
        :param redirect_uri: (str) the redirect URI used in the authorization request
        :return: (str | None) the GitHub access token, or None if GitHub refuses the code
        :raises ServiceUnavailableError: if the response is unusable or the app is misconfigured.
        """
        token = await self._send(
            client,
            GithubTokenResponse,
            "POST",
            self.TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
        )

        if token.error is not None:
            if token.error in GithubAppErrors:
                logger.error("[GitHub Provider]: GitHub rejected the OAuth app's own configuration")
                raise ServiceUnavailableError("The GitHub OAuth app is misconfigured")
            return None

        if not token.access_token:
            logger.warning("[GitHub Provider]: token response had no access token")
            raise ServiceUnavailableError("GitHub sent no access token")

        return token.access_token

    @staticmethod
    def _primary_verified_email(emails: GithubEmails) -> str | None:
        """
        Find the primary email address if GitHub has verified it.

        :param emails: (GithubEmails) the user's email addresses
        :return: (str | None) the primary verified email, or None.
        """
        return next((e.email for e in emails.root if e.primary and e.verified), None)
