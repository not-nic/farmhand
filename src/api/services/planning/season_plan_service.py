"""
Python module containing a Season Plan Service to build a season's planning table and farmland plans.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FieldEventKind, SeasonStatus
from src.api.core.db.models import Season, SeasonFarmland
from src.api.core.repositories import (
    FarmlandRepository,
    SeasonFarmlandEventRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.seasons.planning import (
    FarmlandPlanHeader,
    FarmlandPlanResponse,
    LimePlanResponse,
    LimeZoneResponse,
    RotationEntry,
    SeasonPlanResponse,
    SeasonPlanRow,
)
from src.api.services.calculations.game_values import IDEAL_PH, PH_DROP_PER_HARVEST
from src.api.services.calculations.lime import LimeCalculator, LimePlanResult, LimeStatus
from src.api.services.planning.flag_service import FlagService
from src.api.services.planning.lime_plan_service import LimePlanService
from src.api.services.planning.nitrogen_plan_service import NitrogenPlanService


class SeasonPlanService:
    """
    Service for a season's planning table, farmland plans and field events.
    """

    ROTATION_DISTANCES = (4, 3, 2, 1, 0)

    def __init__(
        self,
        seasons: SeasonRepository,
        season_farmlands: SeasonFarmlandRepository,
        farmlands: FarmlandRepository,
        events: SeasonFarmlandEventRepository,
        nitrogen: NitrogenPlanService,
        lime: LimePlanService,
        flags: FlagService,
    ) -> None:
        self.seasons = seasons
        self.season_farmlands = season_farmlands
        self.farmlands = farmlands
        self.events = events
        self.nitrogen = nitrogen
        self.lime = lime
        self.flags = flags

    @classmethod
    def from_db(cls, db: AsyncSession) -> SeasonPlanService:
        """
        Create the service from a database session.

        :param db: (AsyncSession) the database session.
        :return: (SeasonPlanService) the service.
        """
        nitrogen = NitrogenPlanService.from_db(db)
        lime = LimePlanService()
        return cls(
            SeasonRepository(db),
            SeasonFarmlandRepository(db),
            FarmlandRepository(db),
            SeasonFarmlandEventRepository(db),
            nitrogen,
            lime,
            FlagService(lime, nitrogen),
        )

    async def build_season_plan(self, season: Season) -> SeasonPlanResponse:
        """
        Build a season's planning table, with a row per field.

        :param season: (Season) the season to plan.
        :return: (SeasonPlanResponse) the planning table.
        """
        farmland_seasons = [
            farmland_season
            for farmland_season in await self.season_farmlands.get_all_for_season(season.id)
            if farmland_season.farmland.is_field
        ]
        rows = [self._build_row(farmland_season) for farmland_season in farmland_seasons]
        return SeasonPlanResponse(number=season.number, status=season.status, rows=rows)

    async def build_farmland_plan(
        self, season: Season, farmland_number: int
    ) -> FarmlandPlanResponse:
        """
        Build a farmland's plan for a season.

        :param season: (Season) the season to plan.
        :param farmland_number: (int) the farmland's number.
        :return: (FarmlandPlanResponse) the farmland's plan.
        :raises: LookupError if the farmland isn't in the season.
        """
        farmland_season = await self.get_season_farmland(season, farmland_number)
        return await self._build_farmland_plan(season, farmland_season)

    async def create_event(
        self,
        season: Season,
        farmland_number: int,
        kind: FieldEventKind,
        layer_id: UUID | None,
        pass_number: int | None = None,
    ) -> FarmlandPlanResponse:
        """
        Record a field event on a farmland's season.

        :param season: (Season) the season to record the event in.
        :param farmland_number: (int) the farmland's number.
        :param kind: (FieldEventKind) the kind of event.
        :param layer_id: (UUID | None) the nitrogen layer to apply.
        :param pass_number: (int | None) the default nitrogen layer to apply, when none are stored.
        :return: (FarmlandPlanResponse) the farmland's updated plan.
        :raises: LookupError if the farmland or layer doesn't exist.
        :raises: ValueError if the event is already recorded or the farmland can't record work.
        """
        farmland_season = await self.get_season_farmland(season, farmland_number)
        self._check_can_record(farmland_season)

        if kind == FieldEventKind.NITROGEN_APPLIED:
            await self.nitrogen.apply_layer(farmland_season, layer_id, pass_number)
        else:
            if farmland_season.get_event(kind) is not None:
                raise ValueError(
                    f"A '{kind.value}' event is already recorded for this farmland's season."
                )
            await self.events.create_event(farmland_season.id, kind)

        await self.events.save()
        await self.season_farmlands.refresh(farmland_season, ["events", "layers"])
        return await self._build_farmland_plan(season, farmland_season)

    async def delete_event(
        self, season: Season, farmland_number: int, event_id: UUID
    ) -> FarmlandPlanResponse:
        """
        Delete a recorded field event.

        :param season: (Season) the season to delete the event from.
        :param farmland_number: (int) the farmland's number.
        :param event_id: (UUID) the event to delete.
        :return: (FarmlandPlanResponse) the farmland's updated plan.
        :raises: LookupError if the farmland or event doesn't exist.
        :raises: ValueError if the farmland can't record work.
        """
        farmland_season = await self.get_season_farmland(season, farmland_number)
        self._check_can_record(farmland_season)
        event = next((event for event in farmland_season.events if event.id == event_id), None)
        if event is None:
            raise LookupError(f"Event '{event_id}' not found.")

        await self.events.delete_event(event)
        await self.events.save()
        await self.season_farmlands.refresh(farmland_season, ["events"])
        return await self._build_farmland_plan(season, farmland_season)

    async def get_season_farmland(self, season: Season, farmland_number: int) -> SeasonFarmland:
        """
        Get a farmland's season by its number.

        :param season: (Season) the season to look in.
        :param farmland_number: (int) the farmland's number.
        :return: (SeasonFarmland) the farmland's season.
        :raises: LookupError if the farmland isn't in the season.
        """
        farmland = await self.farmlands.get_farmland_by_number(farmland_number, season.farm_id)
        if farmland is None:
            raise LookupError(f"Farmland '{farmland_number}' not found.")

        farmland_season = farmland.get_season(season.number)
        if farmland_season is None:
            raise LookupError(
                f"No season farmland found for farmland '{farmland_number}' in this season."
            )

        return farmland_season

    async def _build_farmland_plan(
        self, season: Season, farmland_season: SeasonFarmland
    ) -> FarmlandPlanResponse:
        """
        Build a farmland's plan for its season.

        :param season: (Season) the season to plan.
        :param farmland_season: (SeasonFarmland) the farmland's season.
        :return: (FarmlandPlanResponse) the farmland's plan.
        """
        farmland = farmland_season.farmland
        nitrogen_result = self.nitrogen.plan(farmland_season)
        lime_result = self.lime.plan(farmland_season)

        header = FarmlandPlanHeader(
            farmland_number=farmland.number,
            farmland_name=farmland.name,
            crop=farmland_season.crop_type,
            crop_status=farmland_season.crop_status,
            size_ha=farmland.field_size_ha,
            organic=farmland.organic,
            can_record=farmland_season.can_record,
        )

        return FarmlandPlanResponse(
            header=header,
            rotation=await self._build_rotation(season, farmland_season),
            nitrogen=self.nitrogen.response(farmland_season, nitrogen_result),
            lime=self._lime_response(farmland_season, lime_result),
            flags=self.flags.get_flags(farmland_season),
            notes=farmland_season.notes,
        )

    def _build_row(self, season: SeasonFarmland) -> SeasonPlanRow:
        """
        Build one row of the planning table.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (SeasonPlanRow) the row.
        """
        return SeasonPlanRow(
            farmland_number=season.farmland.number,
            farmland_name=season.farmland.name,
            size_ha=season.farmland.field_size_ha,
            organic=season.farmland.organic,
            crop=season.crop_type,
            crop_status=season.crop_status,
            fallow=season.fallow,
            cover_crop=season.cover_crop_type,
            flags=self.flags.get_flags(season),
            can_record=season.can_record,
        )

    @staticmethod
    def _check_can_record(season: SeasonFarmland) -> None:
        """
        Check that work can be recorded on the farmland's season.

        :param season: (SeasonFarmland) the farmland's season.
        :raises: ValueError if the season is completed or the previous season's crop isn't harvested.
        """
        if season.can_record:
            return

        if season.season.status == SeasonStatus.COMPLETED:
            raise ValueError(f"Season '{season.number}' is completed, so it can't be changed.")
        raise ValueError(
            f"Waiting for season '{season.number - 1}' to be harvested before work can be recorded."
        )

    def _lime_response(
        self, season: SeasonFarmland, result: LimePlanResult | None
    ) -> LimePlanResponse | None:
        """
        Build a farmland's lime plan response.

        :param season: (SeasonFarmland) the farmland's season.
        :param result: (LimePlanResult | None) the lime plan, None on a base game farm.
        :return: (LimePlanResponse | None) the lime plan, None on a base game farm.
        """
        if result is None:
            return None

        due_season = LimeCalculator(season.farmland).next_due_season(
            season.number,
            result.harvests_since_limed,
            limed_this_season=result.status == LimeStatus.LIMED,
            harvest_this_season=season.is_cropped,
        )
        limed_event = season.get_event(FieldEventKind.LIMED)

        return LimePlanResponse(
            status=result.status,
            ph_drop_range=result.ph_drop_range,
            rate_range=result.rate_range,
            field_total_l=result.field_total_liters,
            cost=result.cost,
            harvests_since_limed=result.harvests_since_limed,
            next_due_season=due_season,
            last_limed_season=season.last_limed,
            event_id=limed_event.id if limed_event else None,
            zones=self._lime_zones(season, result),
        )

    @staticmethod
    def _lime_zones(season: SeasonFarmland, result: LimePlanResult) -> list[LimeZoneResponse]:
        """
        Build a farmland's pH per soil type, with any pH entered this season.

        :param season: (SeasonFarmland) the farmland's season.
        :param result: (LimePlanResult) the lime plan.
        :return: (list[LimeZoneResponse]) a zone per soil type on the farmland.
        """
        entered = season.ph or {}
        soil_composition = season.farmland.soil_composition
        return [
            LimeZoneResponse(
                soil=soil,
                share=soil_composition.get(soil) / 100,
                ideal_ph=IDEAL_PH.get(soil),
                ph_drop_per_harvest=PH_DROP_PER_HARVEST.get(soil),
                ph=entered.get(soil),
                estimated_ph=IDEAL_PH.get(soil) - result.ph_drop_per_soil.get(soil),
            )
            for soil in soil_composition.types
        ]

    async def _build_rotation(
        self, season: Season, farmland_season: SeasonFarmland
    ) -> list[RotationEntry]:
        """
        Build the farmland's crop rotation for the last four seasons and this one.

        :param season: (Season) the current season.
        :param farmland_season: (SeasonFarmland) the farmland's current season.
        :return: (list[RotationEntry]) the rotation entries, including seasons the farmland isn't in.
        """
        farm_numbers = {
            other.number for other in await self.seasons.get_all_for_farm(season.farm_id)
        }
        farmland_seasons = {other.number: other for other in farmland_season.farmland.seasons}

        entries = []
        for distance in self.ROTATION_DISTANCES:
            number = season.number - distance
            if number not in farm_numbers:
                continue

            other = farmland_seasons.get(number)
            entries.append(
                RotationEntry(
                    season_number=number,
                    label="This season" if distance == 0 else f"Season {number}",
                    crop=other.crop_type if other else None,
                    fallow=bool(other and other.fallow),
                    current=distance == 0,
                )
            )
        return entries
