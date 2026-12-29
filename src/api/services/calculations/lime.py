"""
Python module containing a Lime Calculator to compute when a farmland should be 'limed'.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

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


class LimeStatus(StrEnum):
    """
    Whether a farmland is due lime this season.
    """

    NOT_DUE = "not_due"
    DUE = "due"
    LIMED = "limed"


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
        """
        Convert a pH drop to the lime needed to correct it.

        :param ph_drop: (float) how far the pH is below its ideal.
        :return: (float) the litres of lime per hectare.
        """
        return (ph_drop / LIME_PH_STEP) * LIME_LITERS_PER_HA_PER_STEP

    def harvests_from_ph(self, ph: dict[str, float]) -> int | None:
        """
        Convert an entered pH to harvests since liming, averaged by each soil's share.

        :param ph: (dict[str, float]) the pH entered for each soil type.
        :return: (int | None) the nearest whole harvest, None if no entered soil is on the farmland.
        """
        harvests_per_soil = SoilTypeValues(
            **{
                soil.value: max(0.0, IDEAL_PH.get(soil) - ph[soil]) / PH_DROP_PER_HARVEST.get(soil)
                for soil in self.soil.types
                if soil in ph
            }
        )
        harvests = self.soil.average(harvests_per_soil)
        return None if harvests is None else math.floor(harvests + 0.5)
