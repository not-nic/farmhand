"""
NitrogenLayer Repository containing nitrogen layer database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models.seasons import NitrogenLayer
from src.api.core.repositories import Repository
from src.api.services.calculations.game_values import LayerRole, NitrogenSource


@dataclass(frozen=True)
class NitrogenLayerValues:
    """
    A nitrogen layer's field values, for bulk creation.
    """

    role: LayerRole
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float | None


class NitrogenLayerRepository(Repository[NitrogenLayer]):
    """
    NitrogenLayer Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, NitrogenLayer)

    async def get_all_for_season_farmland(self, season_farmland_id: UUID) -> list[NitrogenLayer]:
        """
        Get a season farmland's configured nitrogen layers, ordered by pass number.
        :param season_farmland_id: the id of the season farmland.
        :return: (list[NitrogenLayer]) the season farmland's layers.
        """
        stmt = (
            select(NitrogenLayer)
            .where(NitrogenLayer.season_farmland_id == season_farmland_id)
            .order_by(NitrogenLayer.pass_number)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def delete_for_season_farmland(
        self, season_farmland_id: UUID, keep_ids: set[UUID]
    ) -> None:
        """
        Delete a season farmland's nitrogen layers other than keep_ids, without committing.

        :param season_farmland_id: (UUID) the id of the season farmland.
        :param keep_ids: (set[UUID]) the ids of layers to keep.
        """
        for layer in await self.get_all_for_season_farmland(season_farmland_id):
            if layer.id not in keep_ids:
                await self.db.delete(layer)
        await self.db.flush()

    async def bulk_create(
        self, season_farmland_id: UUID, layers: list[NitrogenLayerValues]
    ) -> list[NitrogenLayer]:
        """
        Add a season farmland's nitrogen layers, without committing.

        :param season_farmland_id: (UUID) the id of the season farmland.
        :param layers: (list[NitrogenLayerValues]) the layers' field values.
        :return: (list[NitrogenLayer]) the created layers.
        """
        created = []
        for layer in layers:
            db_layer = NitrogenLayer(
                season_farmland_id=season_farmland_id,
                role=layer.role,
                pass_number=layer.pass_number,
                source=layer.source,
                kg_per_ha=layer.kg_per_ha,
            )
            self.db.add(db_layer)
            created.append(db_layer)
        await self.db.flush()
        return created
