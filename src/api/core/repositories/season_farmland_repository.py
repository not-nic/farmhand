"""
SeasonFarmland Repository containing season farmland 'card' database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from src.api.constants import SeasonFarmlandStage
from src.api.core.db.models.seasons import SeasonFarmland
from src.api.core.repositories import Repository


class SeasonFarmlandRepository(Repository[SeasonFarmland]):
    """
    SeasonFarmland Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: Session):
        super().__init__(db, SeasonFarmland)

    def get_by_season_and_farmland(
        self, season_id: UUID, farmland_id: UUID
    ) -> SeasonFarmland | None:
        """
        Get a season farmland card by its season and farmland ids.
        :param season_id: the id of the season.
        :param farmland_id: the id of the farmland.
        :return: (SeasonFarmland) the card if it exists, else None.
        """
        stmt = select(SeasonFarmland).where(
            and_(
                SeasonFarmland.season_id == season_id,
                SeasonFarmland.farmland_id == farmland_id,
            )
        )
        return self.db.execute(stmt).scalars().first()

    def get_all_for_season(
        self, season_id: UUID, stage: SeasonFarmlandStage | None = None
    ) -> list[SeasonFarmland]:
        """
        Get all season farmland cards for a season, optionally filtered by stage.
        :param season_id: the id of the season.
        :param stage: filter to only cards at a given stage.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.season_id == season_id)

        if stage is not None:
            stmt = stmt.where(SeasonFarmland.stage == stage)

        return list(self.db.execute(stmt).scalars().all())

    def get_all_for_farmland(self, farmland_id: UUID) -> list[SeasonFarmland]:
        """
        Get all season farmland cards (crop history) for a farmland, across every season.
        :param farmland_id: the id of the farmland.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.farmland_id == farmland_id)
        return list(self.db.execute(stmt).scalars().all())

    def bulk_create_cards(self, season_id: UUID, farmland_ids: list[UUID]) -> list[SeasonFarmland]:
        """
        Bulk create season farmland cards for a season, one per farmland id given.
        :param season_id: the id of the season the cards belong to.
        :param farmland_ids: the ids of the farmlands to create cards for.
        :return: the newly created cards.
        """
        created = [
            SeasonFarmland(season_id=season_id, farmland_id=farmland_id)
            for farmland_id in farmland_ids
        ]
        self.db.add_all(created)
        self.db.commit()

        for card in created:
            self.db.refresh(card)

        return created
