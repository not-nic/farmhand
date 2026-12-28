"""
Python module containing a Season Plan Service to build a season's planning table and farmland plans.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FarmTypes, FieldEventKind, SeasonStatus
from src.api.core.db.models import Farmland, Season, SeasonFarmland
from src.api.core.repositories import (
    FarmlandRepository,
    SeasonFarmlandEventRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.seasons.planning import (
    FarmlandPlanHeader,
    FarmlandPlanResponse,
    FlagResponse,
    LimePlanResponse,
    LimeZoneResponse,
    Range,
    RotationEntry,
    SeasonPlanResponse,
    SeasonPlanRow,
)
from src.api.services.calculations.flags import Flag, FlagCalculator, FlagKind, FlagState
from src.api.services.calculations.game_values import IDEAL_PH, PH_DROP_PER_HARVEST
from src.api.services.calculations.lime import (
    LimeCalculator,
    LimeHistory,
    LimePlanResult,
    LimeStatus,
)
from src.api.services.calculations.nitrogen import NitrogenPlanResult
from src.api.services.calculations.soil_zones import SoilZones
from src.api.services.planning.nitrogen_plan_service import NitrogenPlanService


class SeasonPlanService:
    """
    Service for a season's planning table, farmland plans and field events.
    """

    ROTATION_DISTANCES = (4, 3, 2, 1, 0)
    FLAG_EVENT_KINDS: dict[FlagKind, FieldEventKind] = {
        FlagKind.PLOW: FieldEventKind.PLOWED,
        FlagKind.COVER_CROP: FieldEventKind.COVER_CROP_SOWN,
        FlagKind.SOW: FieldEventKind.SOWN,
        FlagKind.ROLL: FieldEventKind.ROLLED,
        FlagKind.LIME: FieldEventKind.LIMED,
        FlagKind.SPRAY: FieldEventKind.SPRAYED,
        FlagKind.WEED: FieldEventKind.WEEDED,
    }

    def __init__(
        self,
        seasons: SeasonRepository,
        season_farmlands: SeasonFarmlandRepository,
        farmlands: FarmlandRepository,
        events: SeasonFarmlandEventRepository,
        nitrogen: NitrogenPlanService,
    ) -> None:
        self.seasons = seasons
        self.season_farmlands = season_farmlands
        self.farmlands = farmlands
        self.events = events
        self.nitrogen = nitrogen

    @classmethod
    def from_db(cls, db: AsyncSession) -> SeasonPlanService:
        """
        Create the service from a database session.

        :param db: (AsyncSession) the database session.
        :return: (SeasonPlanService) the service.
        """
        return cls(
            SeasonRepository(db),
            SeasonFarmlandRepository(db),
            FarmlandRepository(db),
            SeasonFarmlandEventRepository(db),
            NitrogenPlanService.from_db(db),
        )

    async def build_season_plan(self, season: Season) -> SeasonPlanResponse:
        """
        Build a season's planning table, with a row per field.

        :param season: (Season) the season to plan.
        :return: (SeasonPlanResponse) the planning table.
        """
        season_farmlands = await self.season_farmlands.get_all_for_season(season.id)
        rows = [
            await self._build_row(season, season_farmland)
            for season_farmland in season_farmlands
            if season_farmland.farmland.is_field
        ]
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
        season_farmland = await self.get_season_farmland(season, farmland_number)
        farmland = season_farmland.farmland
        previous = await self._previous_card(season, farmland.id)

        header = FarmlandPlanHeader(
            farmland_number=farmland.number,
            farmland_name=farmland.name,
            crop=season_farmland.crop.fruit_type if season_farmland.crop else None,
            crop_status=season_farmland.crop_status,
            size_ha=farmland.field_size_ha,
            organic=farmland.organic,
            can_record=self._can_record(season, previous),
        )
        nitrogen_result = self.nitrogen.plan(season_farmland)

        return FarmlandPlanResponse(
            header=header,
            rotation=await self._build_rotation(season, farmland.id),
            nitrogen=self.nitrogen.response(season_farmland, nitrogen_result),
            lime=await self._lime_response(season, season_farmland),
            flags=await self._build_flags(season, season_farmland, nitrogen_result, previous),
            notes=season_farmland.notes,
        )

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
        season_farmland = await self.get_season_farmland(season, farmland_number)
        await self._check_can_record(season, season_farmland)

        if kind == FieldEventKind.NITROGEN_APPLIED:
            await self.nitrogen.apply_layer(season_farmland, layer_id, pass_number)
        else:
            if (
                await self.events.get_by_season_farmland_and_kind(season_farmland.id, kind)
                is not None
            ):
                raise ValueError(
                    f"A '{kind.value}' event is already recorded for this farmland's season."
                )
            await self.events.create_event(season_farmland.id, kind)

        await self.events.save()
        await self.season_farmlands.refresh(season_farmland, ["events", "layers"])
        return await self.build_farmland_plan(season, farmland_number)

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
        season_farmland = await self.get_season_farmland(season, farmland_number)
        await self._check_can_record(season, season_farmland)
        event = next((event for event in season_farmland.events if event.id == event_id), None)
        if event is None:
            raise LookupError(f"Event '{event_id}' not found.")

        await self.events.delete_event(event)
        await self.events.save()
        await self.season_farmlands.refresh(season_farmland, ["events"])
        return await self.build_farmland_plan(season, farmland_number)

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

        season_farmland = await self.season_farmlands.get_by_season_and_farmland(
            season.id, farmland.id
        )
        if season_farmland is None:
            raise LookupError(
                f"No season farmland found for farmland '{farmland_number}' in this season."
            )

        return season_farmland

    async def outstanding_flags(
        self, season: Season, season_farmland: SeasonFarmland
    ) -> frozenset[FlagKind]:
        """
        Get the flags still to do on a farmland's season.

        :param season: (Season) the season to check.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (frozenset[FlagKind]) the outstanding flags.
        """
        previous = await self._previous_card(season, season_farmland.farmland_id)
        flags = await self._build_flags(
            season, season_farmland, self.nitrogen.plan(season_farmland), previous
        )
        return frozenset(flag.kind for flag in flags if flag.state == FlagState.REQUIRED)

    async def active_outstanding_flags(self, farmland: Farmland) -> frozenset[FlagKind]:
        """
        Get the flags still to do on a farmland in the active season.

        :param farmland: (Farmland) the farmland to check.
        :return: (frozenset[FlagKind]) the outstanding flags, empty with no active season.
        """
        active_season = await self.seasons.get_active(farmland.farm_id)
        if active_season is None:
            return frozenset()

        return await self.farmland_outstanding_flags(active_season, farmland)

    async def farmland_outstanding_flags(
        self, season: Season, farmland: Farmland
    ) -> frozenset[FlagKind]:
        """
        Get the flags still to do on a farmland in a season.

        :param season: (Season) the season to check.
        :param farmland: (Farmland) the farmland to check.
        :return: (frozenset[FlagKind]) the outstanding flags, empty when the farmland isn't in the season.
        """
        season_farmland = await self.season_farmlands.get_by_season_and_farmland(
            season.id, farmland.id
        )
        if season_farmland is None:
            return frozenset()

        return await self.outstanding_flags(season, season_farmland)

    async def _build_row(self, season: Season, season_farmland: SeasonFarmland) -> SeasonPlanRow:
        """
        Build one row of the planning table.

        :param season: (Season) the season of the row.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (SeasonPlanRow) the row.
        """
        previous = await self._previous_card(season, season_farmland.farmland_id)
        return SeasonPlanRow(
            farmland_number=season_farmland.farmland.number,
            farmland_name=season_farmland.farmland.name,
            size_ha=season_farmland.farmland.field_size_ha,
            organic=season_farmland.farmland.organic,
            crop=season_farmland.crop.fruit_type if season_farmland.crop else None,
            crop_status=season_farmland.crop_status,
            fallow=season_farmland.fallow,
            cover_crop=(
                season_farmland.cover_crop.fruit_type if season_farmland.cover_crop else None
            ),
            flags=await self._build_flags(
                season, season_farmland, self.nitrogen.plan(season_farmland), previous
            ),
            can_record=self._can_record(season, previous),
        )

    async def _build_flags(
        self,
        season: Season,
        season_farmland: SeasonFarmland,
        nitrogen_result: NitrogenPlanResult | None,
        previous: SeasonFarmland | None,
    ) -> list[FlagResponse]:
        """
        Build the flags for a farmland's season.

        :param season: (Season) the season to check.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param nitrogen_result: (NitrogenPlanResult | None) the nitrogen plan, None on a base game farm.
        :param previous: (SeasonFarmland | None) the farmland's card in the previous season.
        :return: (list[FlagResponse]) the farmland's flags.
        """
        recorded_events = {event.kind for event in season_farmland.events}
        previous_crop_root_crop = previous is not None and previous.has_root_crop
        has_crop = season_farmland.crop is not None and not season_farmland.fallow
        needs_rolling = has_crop and season_farmland.crop.needs_rolling

        lime_result = None
        if season_farmland.farmland.farm.farm_type == FarmTypes.PRECISION_FARMING:
            season_farmlands = await self.season_farmlands.get_all_for_farmland(
                season_farmland.farmland_id
            )
            history = LimeCalculator.history(season_farmlands, season.number)
            lime_result = self._lime_plan(season_farmland, history)

        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=previous_crop_root_crop,
            needs_rolling=needs_rolling,
            has_crop=has_crop,
            recorded_events=recorded_events,
            crop_name=season_farmland.crop.name if season_farmland.crop else None,
            lime_result=lime_result,
            nitrogen=nitrogen_result,
            organic=season_farmland.farmland.organic,
            has_cover_crop=season_farmland.cover_crop_id is not None,
        )
        return [self._flag_to_response(flag, season_farmland) for flag in flags]

    def _flag_to_response(self, flag: Flag, season_farmland: SeasonFarmland) -> FlagResponse:
        """
        Convert a flag into its response model.

        :param flag: (Flag) the flag.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the flag response.
        """
        event = None
        if flag.state == FlagState.DONE:
            event_kind = self.FLAG_EVENT_KINDS.get(flag.kind)
            event = next(
                (event for event in season_farmland.events if event.kind == event_kind), None
            )

        return FlagResponse(
            kind=flag.kind,
            state=flag.state,
            reason=flag.reason,
            event_id=event.id if event else None,
        )

    async def _previous_card(self, season: Season, farmland_id: UUID) -> SeasonFarmland | None:
        """
        Get the farmland's card in the previous season.

        :param season: (Season) the current season.
        :param farmland_id: (UUID) the farmland to look up.
        :return: (SeasonFarmland | None) last season's card, None if it or the season doesn't exist.
        """
        previous_season = await self.seasons.get_by_number(season.farm_id, season.number - 1)
        if previous_season is None:
            return None

        return await self.season_farmlands.get_by_season_and_farmland(
            previous_season.id, farmland_id
        )

    @staticmethod
    def _can_record(season: Season, previous: SeasonFarmland | None) -> bool:
        """
        Check if work can be recorded on a farmland in the season.

        :param season: (Season) the season to record in.
        :param previous: (SeasonFarmland | None) the farmland's card in the previous season.
        :return: (bool) True in an active season, or a planned one once the previous crop is finished.
        """
        if season.status == SeasonStatus.PLANNED:
            return previous is None or previous.finished
        return season.status == SeasonStatus.ACTIVE

    async def _check_can_record(self, season: Season, season_farmland: SeasonFarmland) -> None:
        """
        Check that work can be recorded on the farmland in the season.

        :param season: (Season) the season to record in.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :raises: ValueError if the season is completed or the previous season's crop isn't harvested.
        """
        previous = await self._previous_card(season, season_farmland.farmland_id)
        if self._can_record(season, previous):
            return

        if season.status == SeasonStatus.COMPLETED:
            raise ValueError(f"Season '{season.number}' is completed, so it can't be changed.")
        raise ValueError(
            f"Waiting for season '{season.number - 1}' to be harvested before work can be recorded."
        )

    def _lime_plan(self, season_farmland: SeasonFarmland, history: LimeHistory) -> LimePlanResult:
        """
        Create a farmland's lime plan from its lime history.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param history: (LimeHistory) the farmland's lime history.
        :return: (LimePlanResult) the lime plan.
        """
        return LimeCalculator(season_farmland.farmland).build_plan(
            history.harvests_since_limed, season_farmland.limed_this_season
        )

    async def _lime_response(
        self, season: Season, season_farmland: SeasonFarmland
    ) -> LimePlanResponse | None:
        """
        Build a farmland's lime plan response.

        :param season: (Season) the season to plan.
        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (LimePlanResponse | None) the lime plan, None on a base game farm.
        """
        if season_farmland.farmland.farm.farm_type != FarmTypes.PRECISION_FARMING:
            return None

        season_farmlands = await self.season_farmlands.get_all_for_farmland(
            season_farmland.farmland_id
        )
        history = LimeCalculator.history(season_farmlands, season.number)
        result = self._lime_plan(season_farmland, history)
        due_season = LimeCalculator(season_farmland.farmland).next_due_season(
            season.number,
            result.harvests_since_limed,
            limed_this_season=result.status == LimeStatus.LIMED,
            harvest_this_season=season_farmland.crop_id is not None and not season_farmland.fallow,
        )
        limed_event = next(
            (event for event in season_farmland.events if event.kind == FieldEventKind.LIMED),
            None,
        )

        return LimePlanResponse(
            status=result.status,
            ph_drop_range=Range.from_rate_range(result.ph_drop_range),
            rate_range=Range.from_rate_range(result.rate_range),
            field_total_l=result.field_total_liters,
            cost=result.cost,
            harvests_since_limed=result.harvests_since_limed,
            next_due_season=due_season,
            last_limed_season=history.limed_season_number,
            event_id=limed_event.id if limed_event else None,
            zones=self._lime_zones(season_farmland, result),
        )

    @staticmethod
    def _lime_zones(
        season_farmland: SeasonFarmland, result: LimePlanResult
    ) -> list[LimeZoneResponse]:
        """
        Build a farmland's pH per soil type, with any pH entered on this season's card.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param result: (LimePlanResult) the lime plan.
        :return: (list[LimeZoneResponse]) a zone per soil type on the farmland.
        """
        entered = season_farmland.ph or {}
        ideal_ph = SoilZones.soil_rate(IDEAL_PH)
        drop_per_harvest = SoilZones.soil_rate(PH_DROP_PER_HARVEST)
        return [
            LimeZoneResponse(
                soil=zone.soil,
                share=zone.share,
                ideal_ph=ideal_ph(zone),
                ph_drop_per_harvest=drop_per_harvest(zone),
                ph=entered.get(zone.soil),
                estimated_ph=ideal_ph(zone) - result.ph_drop_per_zone[zone.soil],
            )
            for zone in LimeCalculator(season_farmland.farmland).zones.zones
        ]

    async def _build_rotation(self, season: Season, farmland_id: UUID) -> list[RotationEntry]:
        """
        Build the farmland's crop rotation for the last four seasons and this one.

        :param season: (Season) the current season.
        :param farmland_id: (UUID) the farmland to check.
        :return: (list[RotationEntry]) the rotation entries.
        """
        seasons_by_number = {
            other.number: other for other in await self.seasons.get_all_for_farm(season.farm_id)
        }

        entries = []
        for distance in self.ROTATION_DISTANCES:
            number = season.number - distance
            other_season = seasons_by_number.get(number)
            if other_season is None:
                continue

            season_farmland = await self.season_farmlands.get_by_season_and_farmland(
                other_season.id, farmland_id
            )
            entries.append(
                RotationEntry(
                    season_number=number,
                    label="This season" if distance == 0 else f"Season {number}",
                    crop=(
                        season_farmland.crop.fruit_type
                        if season_farmland and season_farmland.crop
                        else None
                    ),
                    fallow=bool(season_farmland and season_farmland.fallow),
                    current=distance == 0,
                )
            )
        return entries
