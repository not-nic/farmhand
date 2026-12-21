"""
Season Repository containing season database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import SeasonStatus
from src.api.core.db.models.seasons import Season
from src.api.core.repositories import Repository


class SeasonRepository(Repository[Season]):
    """
    Season Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, Season)

    async def get_by_number(self, farm_id: UUID, number: int) -> Season | None:
        """
        Get a season by its number for a given farm.
        :param farm_id: the id of the farm.
        :param number: the number of the season.
        :return: (Season) the requested season if it exists, else None.
        """
        stmt = select(Season).where(and_(Season.farm_id == farm_id, Season.number == number))
        return (await self.db.execute(stmt)).scalars().first()

    async def get_all_for_farm(self, farm_id: UUID) -> list[Season]:
        """
        Get all seasons for a farm, ordered by number.
        :param farm_id: the id of the farm.
        :return: a list of seasons ordered by number.
        """
        stmt = select(Season).where(Season.farm_id == farm_id).order_by(Season.number)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_active(self, farm_id: UUID) -> Season | None:
        """
        Get the farm's active season, if one exists.
        :param farm_id: the id of the farm.
        :return: (Season) the active season, or None.
        """
        stmt = select(Season).where(
            and_(Season.farm_id == farm_id, Season.status == SeasonStatus.ACTIVE)
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def get_planned(self, farm_id: UUID) -> Season | None:
        """
        Get the farm's planned ('next year') season, if one exists.
        :param farm_id: the id of the farm.
        :return: (Season) the planned season, or None.
        """
        stmt = select(Season).where(
            and_(Season.farm_id == farm_id, Season.status == SeasonStatus.PLANNED)
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def get_max_number(self, farm_id: UUID) -> int:
        """
        Get the highest season number for a farm.
        :param farm_id: the id of the farm.
        :return: the highest season number, or 0 if the farm has no seasons.
        """
        seasons = await self.get_all_for_farm(farm_id)
        return max((season.number for season in seasons), default=0)
