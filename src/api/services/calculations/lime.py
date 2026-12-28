"""
Python module containing a Lime Calculator to compute when a farmland should be 'limed'.
"""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from src.api.constants import FieldEventKind
from src.api.core.db.models import Farmland
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues
from src.api.services.calculations.game_values import (
    IDEAL_PH,
    LIME_DUE_INTERVAL_HARVESTS,
    LIME_HEAVY_DUE_INTERVAL_HARVESTS,
    LIME_LITERS_PER_HA_PER_STEP,
    LIME_PH_STEP,
    LIME_PRICE_PER_LITER,
    PH_DROP_PER_HARVEST,
)

if TYPE_CHECKING:
    from src.api.core.db.models import SeasonFarmland


class LimeStatus(StrEnum):
    """
    Whether a farmland is due lime this season.
    """

    NOT_DUE = "not_due"
    DUE = "due"
    LIMED = "limed"


@dataclass(frozen=True)
class LimeHistory:
    """
    A dataclass containing how many harvests a farmland has had since it was last limed
    and the season number.
    """

    harvests_since_limed: int | None
    limed_season_number: int | None


@dataclass(frozen=True)
class LimePlanResult:
    """
    A farmland's lime estimate for a season.
    """

    status: LimeStatus
    ph_drop_range: Range
    rate_range: Range
    field_total_liters: float
    cost: float
    ideal_ph_range: Range
    harvests_since_limed: int | None
    ph_drop_per_soil: SoilTypeValues


class LimeCalculator:
    """
    Calculates a farmland's lime status and per-zone estimate: how much pH
    has dropped since it was last limed, and how much lime that takes to
    correct.
    """

    def __init__(self, farmland: Farmland) -> None:
        self.soil = farmland.soil_composition
        self.interval_harvests = (
            LIME_HEAVY_DUE_INTERVAL_HARVESTS if self.soil.is_heavy else LIME_DUE_INTERVAL_HARVESTS
        )

    def next_due_season(
        self,
        season_number: int,
        harvests_since_limed: int | None,
        limed_this_season: bool,
        harvest_this_season: bool,
    ) -> int | None:
        """
        Calculate the next season where 'lime' needs to be spread on a farmland.

        :param season_number: (int) the current season.
        :param harvests_since_limed: (int) Harvests since the farmland was 'limed'.
        :param limed_this_season: (bool) if the Farmland has been 'limed'.
        :param harvest_this_season: (bool) if the farmland has a crop, or isn't marked as fallow ground.
        :return: (int | None) the next season to lime in.
        """
        if limed_this_season:
            harvests = 0
        elif harvests_since_limed is None:
            return None
        elif harvests_since_limed >= self.interval_harvests:
            return season_number
        else:
            harvests = harvests_since_limed

        harvests += 1 if harvest_this_season else 0
        return season_number + 1 + max(0, self.interval_harvests - harvests)

    def build_plan(
        self, harvests_since_limed: int | None, limed_this_season: bool
    ) -> LimePlanResult:
        """
        Create the 'lime' plan for a given farmland.

        :param harvests_since_limed: (int) Harvests since the farmland was 'limed'.
        :param limed_this_season: (bool) if the Farmland has been 'limed'.
        :return: (LimePlanResult) the computed lime plan.
        """
        effective_harvests = (
            harvests_since_limed if harvests_since_limed is not None else self.interval_harvests
        )
        ph_drop = SoilTypeValues(
            **{
                soil.value: effective_harvests * PH_DROP_PER_HARVEST.get(soil)
                for soil in self.soil.types
            }
        )
        liters_per_ha = SoilTypeValues(
            **{soil.value: self._liters_per_ha(ph_drop.get(soil)) for soil in self.soil.types}
        )
        field_total_liters = self.soil.total(liters_per_ha)

        return LimePlanResult(
            status=self._status(harvests_since_limed, limed_this_season),
            ph_drop_range=self.soil.min_max(ph_drop),
            rate_range=self.soil.min_max(liters_per_ha),
            field_total_liters=field_total_liters,
            cost=field_total_liters * LIME_PRICE_PER_LITER,
            ideal_ph_range=self.soil.min_max(IDEAL_PH),
            harvests_since_limed=harvests_since_limed,
            ph_drop_per_soil=ph_drop,
        )

    def _status(self, harvests_since_limed: int | None, limed_this_season: bool) -> LimeStatus:
        """
        The 'lime' status of a Farmland.
        :param harvests_since_limed: (int) How many harvests it has been since it was 'limed'.
        :param limed_this_season: (bool) if the field has been 'limed' this season.
        :return: (LimeStatus) the farmland's lime status.
        """
        if limed_this_season:
            return LimeStatus.LIMED
        if harvests_since_limed is None or harvests_since_limed >= self.interval_harvests:
            return LimeStatus.DUE
        return LimeStatus.NOT_DUE

    @staticmethod
    def _liters_per_ha(ph_drop: float) -> float:
        return (ph_drop / LIME_PH_STEP) * LIME_LITERS_PER_HA_PER_STEP

    @staticmethod
    def history(season_farmlands: list[SeasonFarmland], season_number: int) -> LimeHistory:
        """
        Get the lime history for a given farmland and its season.

        :param season_farmlands: (list[SeasonFarmland]) The farmlands state in each season.
        :param season_number: (int) The season being planned.
        :return: (LimeHistory) The farmlands lime history.
        """
        earlier_seasons = [
            season_farmland
            for season_farmland in season_farmlands
            if season_farmland.season.number < season_number
        ]
        limed_numbers = [
            season_farmland.season.number
            for season_farmland in earlier_seasons
            if any(event.kind == FieldEventKind.LIMED for event in season_farmland.events)
        ]
        limed_season_number = max(limed_numbers, default=None)
        ph_season_farmland = max(
            (
                season_farmland
                for season_farmland in season_farmlands
                if season_farmland.ph
                and season_farmland.season.number <= season_number
                and season_farmland.season.number > (limed_season_number or 0)
            ),
            key=lambda season_farmland: season_farmland.season.number,
            default=None,
        )

        start_season = limed_season_number
        start_harvests = 0
        if ph_season_farmland is not None:
            ph_harvests = LimeCalculator._harvests_from_ph(ph_season_farmland)
            if ph_harvests is not None:
                start_season = ph_season_farmland.season.number
                start_harvests = ph_harvests

        if start_season is None:
            return LimeHistory(harvests_since_limed=None, limed_season_number=None)

        harvests = start_harvests + sum(
            1
            for season_farmland in earlier_seasons
            if season_farmland.season.number >= start_season
            and season_farmland.crop_id is not None
            and not season_farmland.fallow
        )
        return LimeHistory(harvests_since_limed=harvests, limed_season_number=limed_season_number)

    @staticmethod
    def _harvests_from_ph(season_farmland: SeasonFarmland) -> int | None:
        """
        Convert the pH entered on a card to harvests since liming, averaged by each soil's share.

        :param season_farmland: (SeasonFarmland) the card the pH was entered on.
        :return: (int | None) the nearest whole harvest, None if no entered soil is on the farmland.
        """
        soil_composition = season_farmland.farmland.soil_composition
        harvests_per_soil = SoilTypeValues(
            **{
                soil.value: max(0.0, IDEAL_PH.get(soil) - season_farmland.ph[soil])
                / PH_DROP_PER_HARVEST.get(soil)
                for soil in soil_composition.types
                if soil in season_farmland.ph
            }
        )
        harvests = soil_composition.average(harvests_per_soil)
        return None if harvests is None else math.floor(harvests + 0.5)
