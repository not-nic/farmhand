"""
Farm Repository containing farm database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models import Farm
from src.api.core.repositories import Repository


class FarmRepository(Repository[Farm]):
    """
    Farm Repository for interaction with the DB
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, Farm)

    async def get_all_for_owner(self, owner_id: UUID) -> list[Farm]:
        """
        Return all farms owned by a user.

        :param owner_id: (UUID) user who owns the farms
        :return: (list[Farm]) the user's farms
        """
        stmt = select(Farm).where(Farm.owner_id == owner_id)
        return list((await self.db.execute(stmt)).scalars().all())
