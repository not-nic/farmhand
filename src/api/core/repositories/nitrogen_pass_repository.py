"""
NitrogenPass Repository containing nitrogen pass database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models.seasons import NitrogenPass
from src.api.core.repositories import Repository


class NitrogenPassRepository(Repository[NitrogenPass]):
    """
    NitrogenPass Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, NitrogenPass)

    async def get_all_for_season_farmland(self, season_farmland_id: UUID) -> list[NitrogenPass]:
        """
        Get a season farmland's nitrogen passes, ordered by pass number.
        :param season_farmland_id: the id of the season farmland.
        :return: (list[NitrogenPass]) the season farmland's passes.
        """
        stmt = (
            select(NitrogenPass)
            .where(NitrogenPass.season_farmland_id == season_farmland_id)
            .order_by(NitrogenPass.pass_number)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def delete_for_season_farmland(
        self, season_farmland_id: UUID, keep_ids: set[UUID]
    ) -> None:
        """
        Delete a season farmland's nitrogen passes other than keep_ids, without committing.

        :param season_farmland_id: (UUID) the id of the season farmland.
        :param keep_ids: (set[UUID]) the ids of passes to keep.
        """
        for nitrogen_pass in await self.get_all_for_season_farmland(season_farmland_id):
            if nitrogen_pass.id not in keep_ids:
                await self.db.delete(nitrogen_pass)
        await self.db.flush()

    async def bulk_create(
        self, season_farmland_id: UUID, passes: list[NitrogenPass]
    ) -> list[NitrogenPass]:
        """
        Add nitrogen passes to a season farmland, without committing.

        :param season_farmland_id: (UUID) the id of the season farmland.
        :param passes: (list[NitrogenPass]) the new passes.
        :return: (list[NitrogenPass]) the added passes.
        """
        for nitrogen_pass in passes:
            nitrogen_pass.season_farmland_id = season_farmland_id
        self.db.add_all(passes)
        await self.db.flush()
        return passes
