"""
Python module containing identity providers and the lookup of their implementations.
"""

from src.api.constants import IdentityProvider
from src.api.services.providers.base_provider import OAuthProvider
from src.api.services.providers.discord import DiscordProvider
from src.api.services.providers.github import GithubProvider

PROVIDERS: dict[IdentityProvider, type[OAuthProvider]] = {
    IdentityProvider.GITHUB: GithubProvider,
    IdentityProvider.DISCORD: DiscordProvider,
}


def get_provider(provider: IdentityProvider) -> OAuthProvider:
    """
    Get the implementation of an identity provider.

    :param provider: (IdentityProvider) the identity provider
    :return: (OAuthProvider) a new instance of its implementation.
    """
    return PROVIDERS[provider]()


__all__ = [
    "PROVIDERS",
    "OAuthProvider",
    "get_provider",
]
