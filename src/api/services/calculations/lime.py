"""
Python module containing a Lime Calculator to compute when a farmland should be 'limed'.
"""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from src.api.constants import FieldEventKind, SoilTypes
from src.api.core.db.models import Farmland
from src.api.services.calculations.game_values import (
    HEAVY_SOIL_TYPES,
    IDEAL_PH,
    LIME_DUE_INTERVAL_HARVESTS,
    LIME_HEAVY_DUE_INTERVAL_HARVESTS,
    LIME_HEAVY_SHARE_THRESHOLD,
    LIME_LITERS_PER_HA_PER_STEP,
    LIME_PH_STEP,
    LIME_PRICE_PER_LITER,
    PH_DROP_PER_HARVEST,
)
from src.api.services.calculations.soil_zones import RateRange, SoilZones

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
    ph_drop_range: RateRange
    rate_range: RateRange
    field_total_liters: float
    cost: float
    ideal_ph_range: RateRange
    harvests_since_limed: int | None
    ph_drop_per_zone: dict[SoilTypes, float]


class LimeCalculator:
    """
    Calculates a farmland's lime status and per-zone estimate: how much pH
    has dropped since it was last limed, and how much lime that takes to
    correct.
    """

    def __init__(self, farmland: Farmland) -> None:
        self.zones = SoilZones.from_field(farmland.field_soil_types, farmland.field_size_ha)
        self.heavy_share = sum(
            zone.share for zone in self.zones.zones if zone.soil in HEAVY_SOIL_TYPES
        )
        self.interval_harvests = (
            LIME_HEAVY_DUE_INTERVAL_HARVESTS
            if self.heavy_share >= LIME_HEAVY_SHARE_THRESHOLD
            else LIME_DUE_INTERVAL_HARVESTS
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
        status = self._status(harvests_since_limed, limed_this_season)
        drop_per_zone = self._ph_drop_per_zone(harvests_since_limed)
        rate_per_zone = {soil: self._liters_per_ha(drop) for soil, drop in drop_per_zone.items()}

        drop_rate = SoilZones.mapping_rate(drop_per_zone)
        rate_rate = SoilZones.mapping_rate(rate_per_zone)
        field_total_liters = self.zones.total(rate_rate)

        return LimePlanResult(
            status=status,
            ph_drop_range=self.zones.range_of(drop_rate),
            rate_range=self.zones.range_of(rate_rate),
            field_total_liters=field_total_liters,
            cost=field_total_liters * LIME_PRICE_PER_LITER,
            ideal_ph_range=self.zones.range_of(SoilZones.soil_rate(IDEAL_PH)),
            harvests_since_limed=harvests_since_limed,
            ph_drop_per_zone=drop_per_zone,
        )

    def _ph_drop_per_zone(self, harvests_since_limed: int | None) -> dict[SoilTypes, float]:
        effective_harvests = (
            harvests_since_limed if harvests_since_limed is not None else self.interval_harvests
        )

        drop_per_zone: dict[SoilTypes, float] = {}
        for zone in self.zones.zones:
            drop_per_harvest = getattr(PH_DROP_PER_HARVEST, zone.soil.value) or 0.0
            drop_per_zone[zone.soil] = effective_harvests * drop_per_harvest

        return drop_per_zone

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
        farmland = season_farmland.farmland
        zones = [
            zone
            for zone in SoilZones.from_field(
                farmland.field_soil_types, farmland.field_size_ha
            ).zones
            if zone.soil in season_farmland.ph
        ]
        if not zones:
            return None

        ideal_ph = SoilZones.soil_rate(IDEAL_PH)
        drop_per_harvest = SoilZones.soil_rate(PH_DROP_PER_HARVEST)
        harvests = sum(
            zone.share
            * max(0.0, ideal_ph(zone) - season_farmland.ph[zone.soil])
            / drop_per_harvest(zone)
            for zone in zones
        )
        return math.floor(harvests / sum(zone.share for zone in zones) + 0.5)
