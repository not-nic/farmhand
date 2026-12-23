"""
User Identity Repository containing identity provider database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import IdentityProvider
from src.api.core.db.models import UserIdentity
from src.api.core.repositories.base_repository import Repository


class UserIdentityRepository(Repository[UserIdentity]):
    """
    User Identity Repository for interaction with the DB
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, UserIdentity)

    async def get_by_provider_user_id(
        self, provider: IdentityProvider, provider_user_id: str
    ) -> UserIdentity | None:
        """
        Get an identity by its provider and the user's id at that provider.

        :param provider: (IdentityProvider) the identity provider
        :param provider_user_id: (str) the user's id at the provider
        :return: (UserIdentity | None) the matching identity, or None.
        """
        stmt = select(UserIdentity).where(
            UserIdentity.provider == provider,
            UserIdentity.provider_user_id == provider_user_id,
        )
        return (await self.db.execute(stmt)).scalars().first()
