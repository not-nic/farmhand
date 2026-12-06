"""
SeasonFarmland Repository containing season farmland 'card' database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import Row, and_, func, select
from sqlalchemy.orm import Session, aliased

from src.api.core.db.models.crops import Crop
from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.seasons import Season, SeasonFarmland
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

    def get_all_for_season(self, season_id: UUID) -> list[SeasonFarmland]:
        """
        Get all season farmland cards for a season.
        :param season_id: the id of the season.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.season_id == season_id)
        return list(self.db.execute(stmt).scalars().all())

    def get_all_for_farmland(self, farmland_id: UUID) -> list[SeasonFarmland]:
        """
        Get all season farmland cards (crop history) for a farmland, across every season.
        :param farmland_id: the id of the farmland.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.farmland_id == farmland_id)
        return list(self.db.execute(stmt).scalars().all())

    def get_crop_history_for_farm(self, farm_id: UUID) -> list[Row]:
        """
        Get every season farmland card with a crop assigned for a farm, joined
        with its season, farmland and crop, ordered by season number then
        farmland number. Cards without a crop are excluded by the inner join.
        :param farm_id: the id of the farm.
        :return: a list of rows with season_number, farmland_number,
        farmland_name, crop and field_size_ha columns.
        """
        member = aliased(Farmland)
        members_size_ha = (
            select(func.coalesce(func.sum(member.size_ha), 0))
            .where(member.combined_into_id == Farmland.id)
            .correlate(Farmland)
            .scalar_subquery()
        )

        stmt = (
            select(
                Season.number.label("season_number"),
                Farmland.number.label("farmland_number"),
                Farmland.name.label("farmland_name"),
                Crop.type.label("crop"),
                (func.coalesce(Farmland.size_ha, 0) + members_size_ha).label("field_size_ha"),
            )
            .select_from(SeasonFarmland)
            .join(Season, SeasonFarmland.season_id == Season.id)
            .join(Farmland, SeasonFarmland.farmland_id == Farmland.id)
            .join(Crop, SeasonFarmland.crop_id == Crop.id)
            .where(Season.farm_id == farm_id)
            .order_by(Season.number, Farmland.number)
        )
        return list(self.db.execute(stmt).all())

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
