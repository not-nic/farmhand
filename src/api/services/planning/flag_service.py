"""
Python module containing a Flag Service to flag the work needed or done on a farmland's season.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FieldEventKind, FlagKind, FlagState
from src.api.core.db.models import SeasonFarmland
from src.api.core.schema.seasons.planning import FlagResponse
from src.api.services.calculations.game_values import SOURCE_LABELS
from src.api.services.calculations.lime import LimePlanResult, LimeStatus
from src.api.services.calculations.nitrogen import NitrogenPlanResult
from src.api.services.planning.lime_plan_service import LimePlanService
from src.api.services.planning.nitrogen_plan_service import NitrogenPlanService


class FlagService:
    """
    Service for the flags on a farmland's season: the work still to do and the work done.
    """

    # Events that mark each flag done (the first is the one linked to the flag), and the reason shown once done.
    FLAG_EVENTS: dict[FlagKind, tuple[tuple[FieldEventKind, ...], str]] = {
        FlagKind.LIME: ((FieldEventKind.LIMED,), "Limed"),
        FlagKind.PLOW: ((FieldEventKind.PLOWED,), "Plowed"),
        FlagKind.COVER_CROP: ((FieldEventKind.COVER_CROP_SOWN,), "Cover crop sown"),
        FlagKind.SOW: ((FieldEventKind.SOWN,), "Sown"),
        FlagKind.ROLL: ((FieldEventKind.ROLLED,), "Rolled"),
        FlagKind.SPRAY: ((FieldEventKind.SPRAYED,), "Sprayed"),
        FlagKind.WEED: ((FieldEventKind.WEEDED, FieldEventKind.SPRAYED), "Weeded"),
    }

    def __init__(self, lime: LimePlanService, nitrogen: NitrogenPlanService) -> None:
        self.lime = lime
        self.nitrogen = nitrogen

    @classmethod
    def from_db(cls, db: AsyncSession) -> FlagService:
        """
        Create the service for a database session.

        :param db: (AsyncSession) the database session.
        :return: (FlagService) the service.
        """
        return cls(LimePlanService(), NitrogenPlanService.from_db(db))

    def get_flags(self, season: SeasonFarmland) -> list[FlagResponse]:
        """
        Get the flags for a farmland's season, if a crop or cover crop is present.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (list[FlagResponse]) the season's flags.
        """
        flags = []
        if season.cover_crop_type is not None:
            flags.append(self._cover_crop_flag(season))

        if not season.is_cropped:
            return flags

        lime_plan = self.lime.plan(season)
        if lime_plan is not None:
            flags.append(self._lime_flag(season, lime_plan))

        flags.extend(
            [
                self._plow_flag(season),
                self._sow_flag(season),
                self._roll_flag(season),
                self._weed_flag(season),
            ]
        )

        nitrogen_plan = self.nitrogen.plan(season)
        if nitrogen_plan is not None:
            if season.farmland.organic and round(nitrogen_plan.below_target_kg_per_ha) > 0:
                flags.append(self._organic_below_target_flag(nitrogen_plan))
            else:
                flags.append(self._fertiliser_flag(FlagKind.ORGANIC_FERTILISER, nitrogen_plan))
            flags.append(self._fertiliser_flag(FlagKind.MINERAL_FERTILISER, nitrogen_plan))

        return flags

    def get_outstanding(self, season: SeasonFarmland | None) -> frozenset[FlagKind]:
        """
        Get the kinds of flag still to do on a farmland's season.

        :param season: (SeasonFarmland | None) the farmland's season, None if it isn't in the season.
        :return: (frozenset[FlagKind]) the required flags, empty with no season.
        """
        if season is None:
            return frozenset()

        return frozenset(
            flag.kind for flag in self.get_flags(season) if flag.state == FlagState.REQUIRED
        )

    def _cover_crop_flag(self, season: SeasonFarmland) -> FlagResponse:
        """
        Build the flag for sowing the season's cover crop.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the cover crop flag.
        """
        return self._event_flag(
            season,
            FlagKind.COVER_CROP,
            required=True,
            required_reason="Cover crop selected, not yet sown",
        )

    def _lime_flag(self, season: SeasonFarmland, lime_plan: LimePlanResult) -> FlagResponse:
        """
        Build the flag for liming, required once the lime plan is due.

        :param season: (SeasonFarmland) the farmland's season.
        :param lime_plan: (LimePlanResult) the farmland's lime plan.
        :return: (FlagResponse) the lime flag.
        """
        harvests = lime_plan.harvests_since_limed
        return self._event_flag(
            season,
            FlagKind.LIME,
            required=lime_plan.status == LimeStatus.DUE,
            required_reason=(
                f"{harvests} harvests since last limed"
                if harvests is not None
                else "No lime record"
            ),
            not_required_reason="Lime not due",
        )

    def _plow_flag(self, season: SeasonFarmland) -> FlagResponse:
        """
        Build the flag for plowing, required after a root crop.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the plow flag.
        """
        previous = season.previous
        return self._event_flag(
            season,
            FlagKind.PLOW,
            required=previous is not None and previous.has_root_crop,
            required_reason="Previous season's crop is a root crop",
            not_required_reason="Previous season's crop isn't a root crop",
        )

    def _sow_flag(self, season: SeasonFarmland) -> FlagResponse:
        """
        Build the flag for sowing the season's crop.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the sow flag.
        """
        return self._event_flag(
            season, FlagKind.SOW, required=True, required_reason="Crop selected, not yet sown"
        )

    def _roll_flag(self, season: SeasonFarmland) -> FlagResponse:
        """
        Build the flag for rolling, required when the crop needs rolling.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the roll flag.
        """
        return self._event_flag(
            season,
            FlagKind.ROLL,
            required=season.crop.needs_rolling,
            required_reason=f"{season.crop.name} needs rolling after sowing",
            not_required_reason="No rolling needed",
        )

    def _weed_flag(self, season: SeasonFarmland) -> FlagResponse:
        """
        Build the flag for weeding an organic farmland, or spraying any other, required unless plowed.

        :param season: (SeasonFarmland) the farmland's season.
        :return: (FlagResponse) the weed or spray flag.
        """
        organic = season.farmland.organic
        return self._event_flag(
            season,
            FlagKind.WEED if organic else FlagKind.SPRAY,
            required=season.get_event(FieldEventKind.PLOWED) is None,
            required_reason=(
                "Weed before weeds take hold" if organic else "Spray before weeds take hold"
            ),
            not_required_reason="Plowed this season, so no weeds",
        )

    def _event_flag(
        self,
        season: SeasonFarmland,
        kind: FlagKind,
        required: bool,
        required_reason: str,
        not_required_reason: str = "",
    ) -> FlagResponse:
        """
        Build a flag that's done by recording an event on the season.

        :param season: (SeasonFarmland) the farmland's season.
        :param kind: (FlagKind) the kind of flag.
        :param required: (bool) whether the flag is required when not done.
        :param required_reason: (str) the reason shown when required.
        :param not_required_reason: (str) the reason shown when not required.
        :return: (FlagResponse) the flag.
        """
        done_events, done_reason = self.FLAG_EVENTS[kind]
        if any(season.get_event(event_kind) is not None for event_kind in done_events):
            event = season.get_event(done_events[0])
            return FlagResponse(
                kind=kind,
                state=FlagState.DONE,
                reason=done_reason,
                event_id=event.id if event else None,
            )

        if required:
            return FlagResponse(kind=kind, state=FlagState.REQUIRED, reason=required_reason)

        return FlagResponse(kind=kind, state=FlagState.NOT_REQUIRED, reason=not_required_reason)

    @staticmethod
    def _organic_below_target_flag(nitrogen_plan: NitrogenPlanResult) -> FlagResponse:
        """
        Build the organic fertiliser flag for an organic farmland whose plan is below its target.

        :param nitrogen_plan: (NitrogenPlanResult) the farmland's nitrogen plan.
        :return: (FlagResponse) the required flag.
        """
        return FlagResponse(
            kind=FlagKind.ORGANIC_FERTILISER,
            state=FlagState.REQUIRED,
            reason=f"{round(nitrogen_plan.below_target_kg_per_ha)} kg/ha below target",
        )

    @staticmethod
    def _fertiliser_flag(kind: FlagKind, nitrogen_plan: NitrogenPlanResult) -> FlagResponse:
        """
        Build the flag for the organic or mineral fertiliser passes, done once all are spread.

        :param kind: (FlagKind) the organic or mineral fertiliser kind.
        :param nitrogen_plan: (NitrogenPlanResult) the farmland's nitrogen plan.
        :return: (FlagResponse) the fertiliser flag.
        """
        organic = kind == FlagKind.ORGANIC_FERTILISER
        passes = [
            item
            for item in nitrogen_plan.passes
            if item.source.is_organic == organic and round(item.kg_per_ha) > 0
        ]
        if not passes:
            if nitrogen_plan.target_kg <= 0:
                reason = "No nitrogen needed"
            else:
                reason = "No organic pass planned" if organic else "No fertiliser pass planned"
            return FlagResponse(kind=kind, state=FlagState.NOT_REQUIRED, reason=reason)

        if all(item.applied for item in passes):
            return FlagResponse(kind=kind, state=FlagState.DONE, reason="Applied")

        names = list(dict.fromkeys(SOURCE_LABELS[item.source] for item in passes))
        reason = f"{' + '.join(names)} planned".capitalize()
        return FlagResponse(kind=kind, state=FlagState.REQUIRED, reason=reason)
