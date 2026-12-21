"""
SeasonFarmlandEvent Repository containing season farmland event database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FieldEventKind
from src.api.core.db.models.seasons import SeasonFarmlandEvent
from src.api.core.repositories import Repository


class SeasonFarmlandEventRepository(Repository[SeasonFarmlandEvent]):
    """
    SeasonFarmlandEvent Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, SeasonFarmlandEvent)

    async def get_all_for_season_farmland(
        self, season_farmland_id: UUID
    ) -> list[SeasonFarmlandEvent]:
        """
        Get every event recorded against a season farmland.
        :param season_farmland_id: the id of the season farmland.
        :return: (list[SeasonFarmlandEvent]) the season farmland's events.
        """
        stmt = select(SeasonFarmlandEvent).where(
            SeasonFarmlandEvent.season_farmland_id == season_farmland_id
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_by_season_farmland_and_kind(
        self, season_farmland_id: UUID, kind: FieldEventKind
    ) -> SeasonFarmlandEvent | None:
        """
        Get a season farmland's event of a given kind, if one exists.
        :param season_farmland_id: the id of the season farmland.
        :param kind: the kind of event to look for.
        :return: (SeasonFarmlandEvent | None) the event, or None.
        """
        stmt = select(SeasonFarmlandEvent).where(
            SeasonFarmlandEvent.season_farmland_id == season_farmland_id,
            SeasonFarmlandEvent.kind == kind,
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def create_event(
        self, season_farmland_id: UUID, kind: FieldEventKind, payload: dict | None = None
    ) -> SeasonFarmlandEvent:
        """
        Record an event against a season farmland, without committing.
        :param season_farmland_id: the id of the season farmland.
        :param kind: the kind of event.
        :param payload: event-specific data, e.g. a nitrogen application snapshot.
        :return: (SeasonFarmlandEvent) the created event.
        """
        return await self.add(
            SeasonFarmlandEvent(season_farmland_id=season_farmland_id, kind=kind, payload=payload)
        )

    async def delete_event(self, event: SeasonFarmlandEvent) -> None:
        """
        Delete a farmland event.
        :param event: the event to delete.
        """
        await self.db.delete(event)
