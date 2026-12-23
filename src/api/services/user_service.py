"""
Python module containing a user service for finding and creating users from identity providers.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import IdentityProvider
from src.api.core.db.models import User, UserIdentity
from src.api.core.logger import logger
from src.api.core.repositories import UserIdentityRepository, UserRepository
from src.api.core.schema.users import ProviderProfile


class UserService:
    """
    Python class for the User Service for managing users that sign in with an identity provider.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.user_repository = UserRepository(db)
        self.identity_repository = UserIdentityRepository(db)

    async def get_or_create_user(
        self, provider: IdentityProvider, profile: ProviderProfile
    ) -> User:
        """
        Find the user for a provider account and update their profile, or create them.

        An inactive user is returned unchanged.

        :param provider: (IdentityProvider) the provider the user signed in with
        :param profile: (ProviderProfile) the profile of the signed in user at the provider
        :return: (User) the existing or newly created user
        """
        identity = await self._get_identity(provider, profile)

        if identity is None:
            logger.info("[User Service]: %s user does not exist, creating a new user", provider)
            user = await self.user_repository.add_provider_user(self._new_user(provider, profile))
            if user is not None:
                await self.user_repository.save()
                return user
            identity = await self._get_identity(provider, profile)

        user = await self.user_repository.get_by_id(identity.user_id)
        if user.is_active:
            user.username = profile.username
            user.email_address = profile.email
            user.avatar_url = profile.avatar_url
            await self.user_repository.save()
        return user

    async def _get_identity(
        self, provider: IdentityProvider, profile: ProviderProfile
    ) -> UserIdentity | None:
        """
        Get the identity of a provider account.

        :param provider: (IdentityProvider) the provider the user signed in with
        :param profile: (ProviderProfile) the profile of the signed in user
        :return: (UserIdentity | None) the identity, or None if the user hasn't signed in before.
        """
        return await self.identity_repository.get_by_provider_user_id(
            provider, profile.provider_user_id
        )

    @staticmethod
    def _new_user(provider: IdentityProvider, profile: ProviderProfile) -> User:
        """
        Build a new user with the identity of a provider account.

        :param provider: (IdentityProvider) the provider the user signed in with
        :param profile: (ProviderProfile) the profile of the signed in user
        :return: (User) the new user, which isn't saved.
        """
        return User(
            username=profile.username,
            email_address=profile.email,
            avatar_url=profile.avatar_url,
            name=profile.name,
            identities=[UserIdentity(provider=provider, provider_user_id=profile.provider_user_id)],
        )
