"""
Season Service Module for managing a farm's seasons and the SeasonFarmland
'cards' that make up each season's board.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import CropStatus, SeasonStatus
from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.db.models.seasons import Season, SeasonFarmland
from src.api.core.logger import logger
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.seasons import (
    CropHistoryEntry,
    CropHistoryResponse,
    CropHistorySeason,
    CropSplitEntry,
    SeasonEstimatesTotals,
    SeasonFarmlandCardResponse,
    SeasonFarmlandUpdate,
    SeasonMetricsResponse,
)
from src.api.services.planning import EstimateService, NitrogenPlanService, SeasonPlanService


class SeasonService:
    """
    Season Service class for creating and managing a farm's seasons and season
    farmland 'cards'.
    """

    def __init__(self, db: AsyncSession):
        self.season_repository = SeasonRepository(db)
        self.season_farmland_repository = SeasonFarmlandRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.crop_repository = CropRepository(db)
        self.season_plan_service = SeasonPlanService.from_db(db)
        self.estimate_service = EstimateService(
            self.season_plan_service, NitrogenPlanService.from_db(db)
        )

    async def get_seasons(self, farm_id: UUID) -> list[Season]:
        """
        Get every season for a farm, ordered by number.
        :param farm_id: the id of the farm.
        :return: a list of seasons.
        """
        return await self.season_repository.get_all_for_farm(farm_id)

    async def get_season_by_number(self, farm_id: UUID, number: int) -> Season:
        """
        Get a season by its number for a given farm.
        :param farm_id: the id of the farm.
        :param number: the number of the season.
        :return: the season.
        :raises: LookupError if the season doesn't exist.
        """
        season = await self.season_repository.get_by_number(farm_id, number)

        if not season:
            logger.info("[Season Service]: Season '%s' not found for farm '%s'.", number, farm_id)
            raise LookupError(f"Season '{number}' not found.")

        return season

    async def create_planned_season(self, farm: Farm) -> Season:
        """
        Create the planned 'next year' season for a farm, with cards for every
        currently owned farmland.
        :param farm: the farm to create the planned season for.
        :return: the newly created planned season.
        :raises: ValueError if the farm already has a planned season.
        """
        if farm.planned_season is not None:
            raise ValueError(f"Farm '{farm.id}' already has a planned season.")

        next_number = await self.season_repository.get_max_number(farm.id) + 1
        season = await self.season_repository.create(
            farm_id=farm.id, number=next_number, status=SeasonStatus.PLANNED
        )

        owned_farmlands = await self._owned_top_level_farmlands(farm.id)
        await self._create_missing_cards(season, owned_farmlands)
        await self.season_repository.save()

        return season

    async def start_season(
        self, farm: Farm, season: Season, harvest_remaining: bool = False
    ) -> None:
        """
        Complete the active season and start the given planned season.
        :param farm: the farm the season belongs to.
        :param season: the (planned) season to start.
        :param harvest_remaining: (bool) whether to mark the active season's unfinished cards harvested.
        :raises: ValueError if the season isn't planned.
        """
        if season.status != SeasonStatus.PLANNED:
            raise ValueError(f"Season '{season.number}' is not planned.")

        active_season = farm.active_season
        if active_season is not None and harvest_remaining:
            cards = await self.season_farmland_repository.get_all_for_season(active_season.id)
            self.season_farmland_repository.mark_harvested(
                [card for card in cards if not card.finished], datetime.now()
            )

        if active_season is not None:
            await self.season_repository.update(
                active_season, status=SeasonStatus.COMPLETED, completed_at=datetime.now()
            )

        await self.season_repository.update(
            season, status=SeasonStatus.ACTIVE, started_at=datetime.now()
        )

        owned_farmlands = await self._owned_top_level_farmlands(farm.id)
        await self._create_missing_cards(season, owned_farmlands)
        await self.season_repository.save()

    async def add_farmland_cards(self, farmland: Farmland) -> None:
        """
        Create a card for the farmland in its farm's active season, and in
        its planned season if one exists, unless a card already exists there.
        :param farmland: (Farmland) the farmland to add cards for.
        """
        if not farmland.is_field:
            return

        for season in await self._active_and_planned_seasons(farmland.farm_id):
            await self._create_missing_cards(season, [farmland])

    async def remove_unstarted_cards(self, farmland: Farmland) -> None:
        """
        Delete the farmland's cards in the active and planned seasons, but
        only the ones that are still empty (no recorded progress).
        :param farmland: (Farmland) the farmland to remove unstarted cards for.
        """
        season_ids = [
            season.id for season in await self._active_and_planned_seasons(farmland.farm_id)
        ]
        cards = await self.season_farmland_repository.get_for_farmlands_in_seasons(
            [farmland.id], season_ids
        )
        await self.season_farmland_repository.delete_all([card for card in cards if card.empty])

    async def remove_farmland_cards(self, farmlands: list[Farmland]) -> None:
        """
        Delete these farmlands' cards in the active and planned seasons.
        :param farmlands: (list[Farmland]) the farmlands to remove cards for.
        """
        if not farmlands:
            return

        season_ids = [
            season.id for season in await self._active_and_planned_seasons(farmlands[0].farm_id)
        ]
        cards = await self.season_farmland_repository.get_for_farmlands_in_seasons(
            [farmland.id for farmland in farmlands], season_ids
        )
        await self.season_farmland_repository.delete_all(cards)

    async def get_board(self, season: Season) -> list[SeasonFarmlandCardResponse]:
        """
        Get every card on a season's board.
        :param season: the season to get the board for.
        :return: a list of card response models.
        """
        cards = await self.season_farmland_repository.get_all_for_season(season.id)
        return [self._card_to_response(card) for card in cards]

    async def get_card(self, season: Season, farmland_number: int) -> SeasonFarmlandCardResponse:
        """
        Get a single card on a season's board by its farmland number.
        :param season: the season the card belongs to.
        :param farmland_number: the number of the farmland.
        :return: the card response model.
        :raises: LookupError if the farmland or its card doesn't exist.
        """
        card = await self._get_card_or_raise(season, farmland_number)
        return self._card_to_response(card)

    async def update_card(
        self, season: Season, farmland_number: int, update: SeasonFarmlandUpdate
    ) -> SeasonFarmlandCardResponse:
        """
        Update (or create) a season's card for a farmland.
        :param season: The season the card belongs to.
        :param farmland_number: The number of the farmland.
        :param update: The update request model.
        :return: The updated card response model.
        :raises: ValueError if the season is completed, or the farmland isn't owned.
        :raises: LookupError if the farmland or the crop type doesn't exist.
        """
        if season.status == SeasonStatus.COMPLETED:
            raise ValueError(f"Season '{season.number}' is completed and can't be edited.")

        farmland = await self.farmland_repository.get_farmland_by_number(
            farmland_number, season.farm_id
        )
        if not farmland:
            raise LookupError(f"Farmland '{farmland_number}' not found.")

        if not farmland.owned:
            raise ValueError(f"Farmland '{farmland_number}' is not owned.")

        if farmland.combined_into_id is not None:
            raise ValueError(f"Farmland '{farmland_number}' is part of a combined field.")

        card = await self.season_farmland_repository.get_by_season_and_farmland(
            season.id, farmland.id
        )
        if card is None:
            card = await self.season_farmland_repository.create(
                season_id=season.id, farmland_id=farmland.id
            )

        update_data = update.model_dump(exclude_unset=True)
        explicit_crop_status = "crop_status" in update_data
        resets_crop_status = "crop" in update_data or update_data.get("fallow") is True

        if "crop" in update_data:
            crop_type = update_data.pop("crop")
            update_data["crop_id"] = await self._resolve_crop_id(season.farm_id, crop_type)
            # Choosing a crop, or "No crop", takes the card out of fallow.
            update_data.setdefault("fallow", False)

        if "cover_crop" in update_data:
            cover_crop_type = update_data.pop("cover_crop")
            update_data["cover_crop_id"] = await self._resolve_crop_id(
                season.farm_id, cover_crop_type
            )

        if update_data.get("fallow"):
            update_data["crop_id"] = None

        if resets_crop_status and not explicit_crop_status:
            update_data["crop_status"] = CropStatus.GROWING
            update_data["harvested_at"] = None
        elif explicit_crop_status:
            if update_data["crop_status"] == CropStatus.HARVESTED:
                if card.crop_status != CropStatus.HARVESTED:
                    update_data["harvested_at"] = datetime.now()
            else:
                update_data["harvested_at"] = None

        if update_data:
            await self.season_farmland_repository.update(card, **update_data)

        return self._card_to_response(card)

    async def get_crop_history(self, farm_id: UUID) -> CropHistoryResponse:
        """
        Get a farm's crop rotation across every season, for dashboard charts
        and a farmland x season rotation grid.
        :param farm_id: the id of the farm.
        :return: the crop history response model.
        """
        seasons = await self.get_seasons(farm_id)
        rows = await self.season_farmland_repository.get_crop_history_for_farm(farm_id)

        return CropHistoryResponse(
            seasons=[
                CropHistorySeason(number=season.number, status=season.status) for season in seasons
            ],
            entries=[
                CropHistoryEntry(
                    season_number=row.season_number,
                    farmland_number=row.farmland_number,
                    farmland_name=row.farmland_name,
                    crop=row.crop,
                    fallow=row.fallow,
                    area_ha=float(row.field_size_ha or 0),
                )
                for row in rows
            ],
        )

    async def get_metrics(self, season: Season) -> SeasonMetricsResponse:
        """
        Calculate a season's area, crop split, stage progress and estimate totals from its fields.
        :param season: the season to calculate metrics for.
        :return: the metrics response model.
        """
        season_cards = await self.season_farmland_repository.get_all_for_season(season.id)
        cards = [card for card in season_cards if card.farmland.is_field]

        total_area_ha = sum(card.farmland.field_size_ha for card in cards)
        cropped_cards = [card for card in cards if card.crop is not None]
        farmed_area_ha = sum(card.farmland.field_size_ha for card in cards if card.crop)
        fallow_area_ha = sum(card.farmland.field_size_ha for card in cards if card.fallow)

        planned_area_ha = farmed_area_ha + fallow_area_ha

        crop_split = self._build_crop_split(cropped_cards, planned_area_ha)
        if fallow_area_ha:
            crop_split.append(self._build_fallow_entry(fallow_area_ha, planned_area_ha))
        crop_split.sort(key=lambda entry: entry.area_ha, reverse=True)

        estimates = await self._build_estimate_totals(season, cropped_cards)

        return SeasonMetricsResponse(
            total_area_ha=total_area_ha,
            farmed_area_ha=farmed_area_ha,
            crop_split=crop_split,
            estimates=estimates,
        )

    async def _get_card_or_raise(self, season: Season, farmland_number: int) -> SeasonFarmland:
        """
        Get a season's card for a farmland number or raise if it doesn't exist.
        :param season: the season the card belongs to.
        :param farmland_number: the number of the farmland.
        :return: the card.
        :raises: LookupError if the farmland or its card doesn't exist.
        """
        farmland = await self.farmland_repository.get_farmland_by_number(
            farmland_number, season.farm_id
        )
        if not farmland:
            raise LookupError(f"Farmland '{farmland_number}' not found.")

        card = await self.season_farmland_repository.get_by_season_and_farmland(
            season.id, farmland.id
        )
        if not card:
            raise LookupError(f"No card found for farmland '{farmland_number}' in this season.")

        return card

    async def _resolve_crop_id(self, farm_id: UUID, crop_type: str | None) -> int | None:
        """
        Resolve a fruit type string into a crop id within a farm, validating it exists.

        :param farm_id: (UUID) the farm to resolve the crop within.
        :param crop_type: (str | None) the fruit type to resolve, or None to clear it.
        :return: (int | None) the crop's id, or None.
        :raises: LookupError if the fruit type doesn't exist on the farm.
        """
        if crop_type is None:
            return None

        crop = await self.crop_repository.get_by_fruit_type(farm_id, crop_type)
        if not crop:
            raise LookupError(f"Invalid crop: '{crop_type}' not found.")

        return crop.id

    async def _owned_top_level_farmlands(self, farm_id: UUID) -> list[Farmland]:
        """
        Get a farm's owned fields, excluding members of a combined field
        (only their main farmland should get a card).
        :param farm_id: the id of the farm.
        :return: a list of owned, top-level fields.
        """
        owned_farmlands = await self.farmland_repository.get_all_for_farm(farm_id, owned=True)
        return [
            farmland
            for farmland in owned_farmlands
            if farmland.is_field and farmland.combined_into_id is None
        ]

    async def _active_and_planned_seasons(self, farm_id: UUID) -> list[Season]:
        """
        Get the farm's active and planned seasons, omitting whichever don't exist.
        :param farm_id: (UUID) the id of the farm.
        :return: (list[Season]) a list of 0, 1 or 2 seasons.
        """
        seasons = [
            await self.season_repository.get_active(farm_id),
            await self.season_repository.get_planned(farm_id),
        ]
        return [season for season in seasons if season is not None]

    async def _create_missing_cards(self, season: Season, farmlands: list[Farmland]) -> None:
        """
        Create a card in the given season for every farmland that doesn't
        already have one.
        :param season: the season to create cards in.
        :param farmlands: the farmlands that should have a card.
        """
        missing = [
            farmland
            for farmland in farmlands
            if await self.season_farmland_repository.get_by_season_and_farmland(
                season.id, farmland.id
            )
            is None
        ]

        if not missing:
            return

        await self.season_farmland_repository.create_season_cards(
            season.id, [farmland.id for farmland in missing]
        )

    @staticmethod
    def _card_to_response(card: SeasonFarmland) -> SeasonFarmlandCardResponse:
        """
        Convert a SeasonFarmland card into its response model.
        :param card: the card to convert.
        :return: the card response model.
        """
        return SeasonFarmlandCardResponse(
            id=card.id,
            farmland_number=card.farmland.number,
            farmland_name=card.farmland.name,
            size_ha=card.farmland.field_size_ha,
            type=card.farmland.type,
            crop=card.crop.fruit_type if card.crop else None,
            cover_crop=card.cover_crop.fruit_type if card.cover_crop else None,
            fallow=card.fallow,
            notes=card.notes,
            crop_status=card.crop_status,
            harvested_at=card.harvested_at,
        )

    @staticmethod
    def _build_crop_split(
        cropped_cards: list[SeasonFarmland], planned_area_ha: float
    ) -> list[CropSplitEntry]:
        """
        Build a split entry per crop, with its area and share of the season's planned area.

        :param cropped_cards: (list[SeasonFarmland]) cards that have a crop
        :param planned_area_ha: (float) planted plus fallow area, the percentage base
        :return: (list[CropSplitEntry]) one entry per crop
        """
        area_by_crop: dict[str, float] = {}
        for card in cropped_cards:
            area_by_crop[card.crop.fruit_type] = (
                area_by_crop.get(card.crop.fruit_type, 0.0) + card.farmland.field_size_ha
            )

        return [
            CropSplitEntry(
                crop=crop_type,
                area_ha=area_ha,
                percent=(area_ha / planned_area_ha * 100) if planned_area_ha else 0.0,
            )
            for crop_type, area_ha in area_by_crop.items()
        ]

    @staticmethod
    def _build_fallow_entry(fallow_area_ha: float, planned_area_ha: float) -> CropSplitEntry:
        """
        Build the split entry for the season's fallow land.

        :param fallow_area_ha: (float) area of the season's fallow cards
        :param planned_area_ha: (float) planted plus fallow area, the percentage base
        :return: (CropSplitEntry) the fallow entry
        """
        return CropSplitEntry(
            fallow=True,
            area_ha=fallow_area_ha,
            percent=fallow_area_ha / planned_area_ha * 100,
        )

    async def _build_estimate_totals(
        self, season: Season, cropped_cards: list[SeasonFarmland]
    ) -> SeasonEstimatesTotals:
        """
        Calculate the totals of the per-card yield, seed, fertiliser and
        income estimates across every card that has a crop assigned.
        :param season: the season the cards belong to.
        :param cropped_cards: the cards that have a crop assigned.
        :return: the summed estimate totals.
        """
        totals = SeasonEstimatesTotals(
            potential_yield=0,
            harvest_value=0,
            seed_usage=0,
            seed_costs=0,
            fertilizer_usage=0,
            fertilizer_costs=0,
            harvest_income=0,
        )

        for card in cropped_cards:
            outstanding = await self.season_plan_service.outstanding_flags(season, card)
            estimates = await self.estimate_service.build_estimates(
                card.farmland, card.crop, outstanding
            )
            totals.potential_yield += estimates.estimated_yield.potential_yield
            totals.harvest_value += estimates.estimated_yield.harvest_value
            totals.seed_usage += estimates.estimated_seed_usage.seed_usage
            totals.seed_costs += estimates.estimated_seed_usage.seed_costs
            totals.fertilizer_usage += estimates.estimated_fertilizer_usage.fertilizer_usage
            totals.fertilizer_costs += estimates.estimated_fertilizer_usage.fertilizer_costs
            totals.harvest_income += estimates.estimated_harvest_income

        return totals
