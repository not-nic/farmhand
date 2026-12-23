"""
SeasonFarmland Repository containing season farmland 'card' database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from src.api.constants import CropStatus, FarmlandType
from src.api.core.db.models.crops import Crop
from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.seasons import Season, SeasonFarmland
from src.api.core.repositories import Repository


class SeasonFarmlandRepository(Repository[SeasonFarmland]):
    """
    SeasonFarmland Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, SeasonFarmland)

    async def get_by_season_and_farmland(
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
        return (await self.db.execute(stmt)).scalars().first()

    async def get_all_for_season(self, season_id: UUID) -> list[SeasonFarmland]:
        """
        Get all season farmland cards for a season.
        :param season_id: the id of the season.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.season_id == season_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_all_for_farmland(self, farmland_id: UUID) -> list[SeasonFarmland]:
        """
        Get all season farmland cards (crop history) for a farmland, across every season.
        :param farmland_id: the id of the farmland.
        :return: a list of cards.
        """
        stmt = select(SeasonFarmland).where(SeasonFarmland.farmland_id == farmland_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_crop_history_for_farm(self, farm_id: UUID) -> list[Row]:
        """
        Get a farm's rotation rows: one per field's planted or fallow card, ordered by
        season then farmland number.

        :param farm_id: (UUID) farm to get history for
        :return: (list[Row]) season_number, farmland_number, farmland_name, crop,
            fallow and field_size_ha per card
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
                Crop.fruit_type.label("crop"),
                SeasonFarmland.fallow.label("fallow"),
                (func.coalesce(Farmland.size_ha, 0) + members_size_ha).label("field_size_ha"),
            )
            .select_from(SeasonFarmland)
            .join(Season, SeasonFarmland.season_id == Season.id)
            .join(Farmland, SeasonFarmland.farmland_id == Farmland.id)
            .outerjoin(Crop, SeasonFarmland.crop_id == Crop.id)
            .where(
                Season.farm_id == farm_id,
                Farmland.type == FarmlandType.FIELD,
                or_(SeasonFarmland.crop_id.is_not(None), SeasonFarmland.fallow),
            )
            .order_by(Season.number, Farmland.number)
        )
        return list((await self.db.execute(stmt)).all())

    async def count_for_crop(self, crop_id: int) -> int:
        """
        Count the season farmland cards using a crop, as either its main crop or cover crop.
        :param crop_id: The id of the crop.
        :return: The number of cards using the crop.
        """
        stmt = select(func.count(SeasonFarmland.id)).where(
            or_(SeasonFarmland.crop_id == crop_id, SeasonFarmland.cover_crop_id == crop_id)
        )
        return (await self.db.execute(stmt)).scalar_one()

    async def create_season_cards(
        self, season_id: UUID, farmland_ids: list[UUID]
    ) -> list[SeasonFarmland]:
        """
        Create a season farmland card for each of the given farmlands, without committing.
        :param season_id: (UUID) the id of the season the cards belong to.
        :param farmland_ids: (list[UUID]) the ids of the farmlands to create cards for.
        :return: (list[SeasonFarmland]) the newly created cards.
        """
        created = [
            SeasonFarmland(season_id=season_id, farmland_id=farmland_id)
            for farmland_id in farmland_ids
        ]
        self.db.add_all(created)
        await self.db.flush()

        return created

    async def get_for_farmlands_in_seasons(
        self, farmland_ids: list[UUID], season_ids: list[UUID]
    ) -> list[SeasonFarmland]:
        """
        Get the cards for the given farmlands within the given seasons.
        :param farmland_ids: (list[UUID]) the farmlands to get cards for.
        :param season_ids: (list[UUID]) the seasons to look in.
        :return: (list[SeasonFarmland]) the matching cards.
        """
        stmt = select(SeasonFarmland).where(
            and_(
                SeasonFarmland.farmland_id.in_(farmland_ids),
                SeasonFarmland.season_id.in_(season_ids),
            )
        )
        return list((await self.db.execute(stmt)).scalars().all())

    def mark_harvested(self, cards: list[SeasonFarmland], harvested_at: datetime) -> None:
        """
        Mark several cards as harvested without committing.
        :param cards: (list[SeasonFarmland]) the cards to mark harvested.
        :param harvested_at: (datetime) when they were harvested.
        """
        for card in cards:
            card.crop_status = CropStatus.HARVESTED
            card.harvested_at = harvested_at

    async def delete_all(self, cards: list[SeasonFarmland]) -> None:
        """
        Delete several cards without committing.
        :param cards: (list[SeasonFarmland]) the cards to delete.
        """
        for card in cards:
            await self.db.delete(card)
