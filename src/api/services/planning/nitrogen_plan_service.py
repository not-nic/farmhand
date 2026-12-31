"""
Python module containing a Nitrogen Plan Service to plan, update and apply a farmland's nitrogen passes.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FieldEventKind, NitrogenSource, NitrogenTiming, SeasonStatus
from src.api.core.db.models import Crop, Farmland, NitrogenPass, SeasonFarmland
from src.api.core.repositories import (
    NitrogenPassRepository,
    SeasonFarmlandEventRepository,
    SeasonFarmlandRepository,
)
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.core.schema.seasons.planning import (
    NitrogenAppliedPayload,
    NitrogenCreditsResponse,
    NitrogenPassResponse,
    NitrogenPassUpdate,
    NitrogenPlanResponse,
    NitrogenPlanUpdate,
)
from src.api.services.calculations.nitrogen import (
    CalculatedPass,
    NitrogenCalculator,
    NitrogenPlanResult,
)
from src.api.services.planning.nitrogen_rules import (
    NitrogenPlanLockedError,
    check_passes_allowed,
    check_spread_passes_unchanged,
)


class NitrogenPlanService:
    """
    Service for a farmland's nitrogen plan: building, updating and applying its passes.
    """

    def __init__(
        self,
        season_farmlands: SeasonFarmlandRepository,
        events: SeasonFarmlandEventRepository,
        passes: NitrogenPassRepository,
    ) -> None:
        self.season_farmlands = season_farmlands
        self.events = events
        self.passes = passes

    @classmethod
    def from_db(cls, db: AsyncSession) -> NitrogenPlanService:
        """
        Create the service from a database session.

        :param db: (AsyncSession) the database session.
        :return: (NitrogenPlanService) the service.
        """
        return cls(
            SeasonFarmlandRepository(db),
            SeasonFarmlandEventRepository(db),
            NitrogenPassRepository(db),
        )

    def plan(self, season: SeasonFarmland) -> NitrogenPlanResult | None:
        """
        Calculate a farmland's nitrogen plan for its season.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (NitrogenPlanResult | None) the nitrogen plan, None on a base game farm or with no crop.
        """
        if not season.farmland.is_precision_farming or season.crop is None:
            return None
        return self._build_plan(season, season.crop, season.farmland)

    def mineral_passes(
        self, farmland: Farmland, crop: Crop, season: SeasonFarmland | None
    ) -> list[CalculatedPass]:
        """
        Calculate the mineral fertiliser passes of a crop's nitrogen plan.

        :param farmland: (Farmland) the farmland to plan for.
        :param crop: (Crop) the crop to plan for.
        :param season: (SeasonFarmland | None) the farmland's season holding the plan, None for the default plan.
        :return: (list[CalculatedPass]) the passes that spread a mineral fertiliser.
        """
        plan = self._build_plan(season, crop, farmland)
        return [item for item in plan.passes if not item.source.is_organic]

    def response(
        self, season: SeasonFarmland, result: NitrogenPlanResult | None
    ) -> NitrogenPlanResponse | None:
        """
        Build a farmland's nitrogen plan response.

        :param season: (SeasonFarmland) the farmland's season.
        :param result: (NitrogenPlanResult | None) the nitrogen plan.
        :return: (NitrogenPlanResponse | None) the nitrogen plan response.
        """
        if result is None:
            return None

        events = season.applied_nitrogen_events
        return NitrogenPlanResponse(
            no_nitrogen_needed=result.target_kg <= 0,
            credits=NitrogenCreditsResponse(
                chopped_straw=season.chopped_straw,
                cover_crop=season.cover_crop_type,
                kg_per_ha=result.credits_kg_per_ha,
            ),
            passes=[
                NitrogenPassResponse(
                    id=item.id,
                    pass_number=item.pass_number,
                    source=item.source,
                    kg_per_ha=item.kg_per_ha,
                    kg_per_ha_range=item.kg_per_ha_range,
                    liters=item.liters,
                    liters_per_ha_range=item.liters_per_ha_range,
                    cost=item.cost,
                    applied=item.applied,
                    event_id=events[item.id].id if item.id in events else None,
                    timing=item.timing,
                    due_month=item.due_month,
                    fills_rest=item.fills_rest,
                    kg_per_soil=item.kg_per_soil,
                    allocated=item.allocated,
                )
                for item in result.passes
            ],
            target_kg_per_ha=result.target_kg_per_ha,
            in_place_kg_per_ha=result.in_place_kg_per_ha,
            nitrogen_targets=result.nitrogen_targets,
            planned_kg_per_ha=result.planned_kg_per_ha,
            in_place_kg_per_soil=result.in_place_kg_per_soil,
            organic_rate_kg_per_ha=result.organic_rate_kg_per_ha,
            source_options=[
                source
                for source in NitrogenSource
                if source.is_organic or not season.farmland.organic
            ],
        )

    async def update(
        self, season: SeasonFarmland, update: NitrogenPlanUpdate
    ) -> NitrogenPlanResponse:
        """
        Update a farmland's nitrogen passes, keeping any that are spread.

        :param season: (SeasonFarmland) the farmland's season.
        :param update: (NitrogenPlanUpdate) the new passes and chopped straw flag, no passes leaves the saved ones.
        :return: (NitrogenPlanResponse) the updated nitrogen plan.
        :raises: ValueError if the farm isn't Precision Farming, there's no crop, or a pass is invalid.
        :raises: NitrogenPlanLockedError if the season is completed, or the update changes a spread pass.
        """
        if season.season.status == SeasonStatus.COMPLETED:
            raise NitrogenPlanLockedError("A completed season's nitrogen plan can't be changed.")
        if not season.farmland.is_precision_farming:
            raise ValueError("Nitrogen plans are only available on Precision Farming farms.")
        if season.crop is None:
            raise ValueError("This farmland has no crop assigned for this season.")

        if update.passes is not None:
            await self._replace_passes(season, update.passes)
        if update.chopped_straw is not None:
            season.chopped_straw = update.chopped_straw
        await self.season_farmlands.save()
        await self.season_farmlands.refresh(season, ["passes"])

        return self.response(season, self.plan(season))

    async def _replace_passes(
        self, season: SeasonFarmland, requested: list[NitrogenPassUpdate]
    ) -> None:
        """
        Replace a season's unspread passes with the requested ones, keeping any that are spread.

        :param season: (SeasonFarmland) the farmland's season.
        :param requested: (list[NitrogenPassUpdate]) the requested passes, in order.
        :raises: ValueError if a pass is invalid.
        :raises: NitrogenPlanLockedError if the update changes a spread pass.
        """
        spread = [item for item in season.passes if item.id in season.applied_nitrogen_events]
        spread_ids = {item.id for item in spread}
        spread_numbers = {item.pass_number for item in spread}
        check_spread_passes_unchanged(season.passes, spread_ids, requested)
        check_passes_allowed(season.farmland.organic, requested, spread_numbers)

        await self.passes.delete_for_season_farmland(season.id, spread_ids)
        await self.passes.bulk_create(
            season.id,
            [
                NitrogenPass(
                    pass_number=number,
                    source=item.source,
                    kg_per_ha=item.kg_per_ha,
                    timing=item.timing,
                    allocated=False,
                )
                for number, item in enumerate(requested, start=1)
                if number not in spread_numbers
            ],
        )

    def switch_sources(self, farmland: Farmland) -> None:
        """
        Match a farmland's unspread passes to whether it's organic, leaving completed seasons as they are.

        :param farmland: (Farmland) the farmland that was switched to or from organic.
        """
        finishing_source = self._finishing_source(farmland.organic)
        for season in farmland.seasons:
            if season.season.status == SeasonStatus.COMPLETED:
                continue

            passes = season.passes if farmland.organic else season.passes[-1:]
            for nitrogen_pass in passes:
                spread = nitrogen_pass.id in season.applied_nitrogen_events
                if not spread and nitrogen_pass.source.is_organic != farmland.organic:
                    nitrogen_pass.source = finishing_source

    async def apply_pass(
        self, season: SeasonFarmland, pass_id: UUID | None, pass_number: int | None
    ) -> None:
        """
        Mark a nitrogen pass as spread, recording what it spreads now.

        :param season: (SeasonFarmland) the farmland's season.
        :param pass_id: (UUID | None) the pass to apply.
        :param pass_number: (int | None) the pass's position, when no pass_id is given.
        :raises: LookupError if the pass doesn't exist.
        :raises: ValueError if there's no crop, no pass is given, or it's already spread.
        """
        if season.crop is None:
            raise ValueError("This farmland has no crop assigned for this season.")
        if pass_id is None and pass_number is None:
            raise ValueError("A 'nitrogen_applied' event needs a pass_id or pass_number.")

        if not season.passes:
            await self.passes.bulk_create(season.id, self._default_passes(season.farmland.organic))
            await self.season_farmlands.refresh(season, ["passes"])

        nitrogen_pass = next(
            (
                item
                for item in season.passes
                if item.id == pass_id or (pass_id is None and item.pass_number == pass_number)
            ),
            None,
        )
        if nitrogen_pass is None:
            raise LookupError(f"Nitrogen pass '{pass_id or pass_number}' not found.")
        if nitrogen_pass.id in season.applied_nitrogen_events:
            raise ValueError(f"Nitrogen pass '{nitrogen_pass.id}' is already spread.")

        plan = self._build_plan(season, season.crop, season.farmland)
        calculated = plan.passes[season.passes.index(nitrogen_pass)]
        payload = NitrogenAppliedPayload(
            pass_id=nitrogen_pass.id,
            source=nitrogen_pass.source,
            kg_per_soil=calculated.kg_per_soil,
            total_kg=calculated.total_kg,
        )
        await self.events.create_event(
            season.id,
            FieldEventKind.NITROGEN_APPLIED,
            payload.model_dump(mode="json", by_alias=True),
        )

    def _build_plan(
        self, season: SeasonFarmland | None, crop: Crop, farmland: Farmland
    ) -> NitrogenPlanResult:
        """
        Calculate a crop's nitrogen plan on a farmland from the season's passes, or the default plan.

        :param season: (SeasonFarmland | None) the farmland's season, None for the default plan.
        :param crop: (Crop) the crop to plan for.
        :param farmland: (Farmland) the farmland to plan for.
        :return: (NitrogenPlanResult) the plan.
        """
        events = season.applied_nitrogen_events if season else {}
        spread: dict[UUID, SoilTypeValues] = {
            pass_id: NitrogenAppliedPayload.model_validate(event.payload).kg_per_soil
            for pass_id, event in events.items()
        }
        return NitrogenCalculator(crop, farmland).build_plan(
            bool(season and season.chopped_straw),
            bool(season and season.cover_crop_type),
            (season.passes if season else []) or self._default_passes(farmland.organic),
            spread,
        )

    @staticmethod
    def _finishing_source(organic: bool) -> NitrogenSource:
        """
        Get the source that finishes a farmland's nitrogen plan by default.

        :param organic: (bool) if the farmland is organic.
        :return: (NitrogenSource) manure on an organic farmland, else solid fertiliser.
        """
        return NitrogenSource.MANURE if organic else NitrogenSource.SOLID_FERTILIZER

    @staticmethod
    def _default_passes(organic: bool) -> list[NitrogenPass]:
        """
        Get the default nitrogen passes: one solid fertiliser pass finishing the plan, none on an organic farmland.

        :param organic: (bool) if the farmland is organic.
        :return: (list[NitrogenPass]) the unsaved passes.
        """
        if organic:
            return []
        return [
            NitrogenPass(
                pass_number=1,
                source=NitrogenSource.SOLID_FERTILIZER,
                timing=NitrogenTiming.SOWING,
                allocated=False,
            )
        ]
