"""
Python module containing a Seed Calculator to plan a crop's seed rates on a farmland.
"""

from dataclasses import dataclass

from src.api.constants import FarmTypes, SoilTypes
from src.api.core.db.models import Crop, Farmland
from src.api.core.schema.precision_farming.precision_farming import (
    SeedRate,
    SeedRates,
    SoilTypeValues,
)
from src.api.services.calculations.game_values import BASE_SEED_PRICE
from src.api.services.calculations.soil_zones import RateRange, SoilZones

__all__ = ["SeedCalculator", "SeedPlanResult", "SeedZoneChoice"]


@dataclass(frozen=True)
class SeedZoneChoice:
    """
    The seed rate level sown on one soil zone.
    """

    level: str | None
    liters_per_ha: float
    yield_factor: float


@dataclass(frozen=True)
class SeedPlanResult:
    """
    A farmland's seed plan for a crop.
    """

    liters: float
    cost: float
    rate_range: RateRange
    choices: dict[SoilTypes, SeedZoneChoice]

    @property
    def yield_factor_by_soil(self) -> SoilTypeValues:
        """
        :return: (SoilTypeValues) the chosen yield factor per soil type.
        """
        return SoilTypeValues(
            **{soil.value: choice.yield_factor for soil, choice in self.choices.items()}
        )


class SeedCalculator:
    """
    Calculates a crop's seed plan for a farmland: the seed rate level sown
    on each soil zone, or the crop's flat rate when it has no seed rates.
    """

    LEVELS = ("low", "medium", "high")

    def __init__(self, crop: Crop, farmland: Farmland) -> None:
        self.crop = crop
        self.farmland = farmland
        self.zones = SoilZones.from_field(farmland.field_soil_types, farmland.field_size_ha)

    @property
    def is_variable_rate(self) -> bool:
        """
        :return: (bool) if the crop is sown at a variable seed rate.
        """
        return (
            bool(self.crop.seed_rates)
            and self.farmland.farm.farm_type == FarmTypes.PRECISION_FARMING
        )

    def build_plan(self) -> SeedPlanResult:
        """
        Create the seed plan for a farmland.

        :return: (SeedPlanResult) the computed seed plan.
        """
        if not self.is_variable_rate:
            return self._flat_plan()

        seed_rates = SeedRates.model_validate(self.crop.seed_rates)
        choices = {
            zone.soil: self._choose_level(seed_rates, zone.soil) for zone in self.zones.zones
        }

        liters_rate = SoilZones.mapping_rate(
            {soil: choice.liters_per_ha for soil, choice in choices.items()}
        )
        liters = self.zones.total(liters_rate)

        return SeedPlanResult(
            liters=liters,
            cost=liters * BASE_SEED_PRICE,
            rate_range=self.zones.range_of(liters_rate),
            choices=choices,
        )

    def _flat_plan(self) -> SeedPlanResult:
        rate = self.crop.seed_liters_per_ha
        liters = self.farmland.field_size_ha * rate
        choices = {
            zone.soil: SeedZoneChoice(level=None, liters_per_ha=rate, yield_factor=1.0)
            for zone in self.zones.zones
        }

        return SeedPlanResult(
            liters=liters,
            cost=liters * BASE_SEED_PRICE,
            rate_range=RateRange(min=rate, max=rate),
            choices=choices,
        )

    @classmethod
    def _choose_level(cls, seed_rates: SeedRates, soil: SoilTypes) -> SeedZoneChoice:
        """
        Pick the seed rate level with the best yield factor for a soil.

        :param seed_rates: (SeedRates) the crop's seed rate levels.
        :param soil: (SoilTypes) the zone's soil type.
        :return: (SeedZoneChoice) the chosen level.
        """
        options = [
            (level, getattr(seed_rates, level), cls._yield_factor(getattr(seed_rates, level), soil))
            for level in cls.LEVELS
        ]
        level, rate, factor = max(options, key=lambda option: (option[2], -option[1].liters_per_ha))
        return SeedZoneChoice(level=level, liters_per_ha=rate.liters_per_ha, yield_factor=factor)

    @staticmethod
    def _yield_factor(rate: SeedRate, soil: SoilTypes) -> float:
        """
        Get a seed rate level's yield factor for a soil.

        :param rate: (SeedRate) the seed rate level.
        :param soil: (SoilTypes) the soil to get the factor for.
        :return: (float) the yield factor.
        """
        if rate.yield_factor is None:
            return 1.0
        factor = getattr(rate.yield_factor, soil.value)
        return factor if factor is not None else 1.0
