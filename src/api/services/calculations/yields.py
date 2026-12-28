"""
Python module containing a Yield Calculator to estimate a crop's yield and income.
"""

from src.api.constants import FarmTypes, FlagKind, SoilTypes
from src.api.core.db.models import Crop, Farmland
from src.api.core.logger import logger
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.game_values import (
    FERTILIZER_EFFECT_PERCENT,
    FULL_PH_BONUS_PERCENT,
    IDEAL_PH,
    LIMED_BONUS_PERCENT,
    MULCHED_BONUS_PERCENT,
    PLOWED_BONUS_PERCENT,
    ROLLED_BONUS_PERCENT,
    WEEDS_BONUS_PERCENT,
)


class YieldCalculator:
    """
    Calculates the expected yield and harvest value of a crop on a farmland.
    """

    def __init__(self, crop: Crop, farmland: Farmland) -> None:
        self.crop = crop
        self.farmland = farmland
        self.soil = farmland.soil_composition

    @property
    def target_ph(self) -> float | None:
        """
        :return: (float | None) the farmland's ideal pH, None with no soil data.
        """
        return self.soil.average(IDEAL_PH)

    def calculate_yield(
        self,
        outstanding: frozenset[FlagKind] = frozenset(),
        seed_yield_factors: SoilTypeValues | None = None,
    ) -> float:
        """
        Calculate the expected yield for the crop on the farmland.

        :param outstanding: (frozenset[FlagKind]) flags still to do this season.
        :param seed_yield_factors: (SoilTypeValues | None) the seed plan's yield factor per soil type.
        :return: (float) the expected yield.
        """
        base_yield = self.crop.yield_per_ha
        expected_yield_per_ha = base_yield + self._base_yield_increases(base_yield, outstanding)

        farm_type = self.farmland.farm.farm_type

        if self.farmland.is_precision_farming:
            ph_bonus_percent = self.soil.average(FULL_PH_BONUS_PERCENT) or 0.0
            expected_yield_per_ha = (
                expected_yield_per_ha * self._yield_multiplier(seed_yield_factors)
            ) + (base_yield * (ph_bonus_percent / 100))
        elif farm_type == FarmTypes.BASE:
            state = self.farmland.base_game_state
            fertilizer_increase = base_yield * (FERTILIZER_EFFECT_PERCENT[state.fertilized] / 100)
            limed_increase = self._bonus(base_yield, state.limed, LIMED_BONUS_PERCENT)
            expected_yield_per_ha += fertilizer_increase + limed_increase
        else:
            logger.error(
                "Farmland: %s - %s not found, cannot calculate yield.", self.farmland.id, farm_type
            )
            raise ValueError("Farm type not found.")

        logger.debug("Base Yield Per Ha: %s for Crop: %s", base_yield, self.crop.name)
        logger.debug(
            "Improved Yield Per Ha: %s for Crop: %s", expected_yield_per_ha, self.crop.name
        )
        return self.farmland.field_size_ha * expected_yield_per_ha

    def estimate_harvest_value(self, estimated_yield: float) -> float:
        """
        Estimate the harvest's sale value.

        :param estimated_yield: (float) the estimated yield of the farmland.
        :return: (float) the estimated harvest value, fixed to 3dp.
        """
        return round(estimated_yield * (self.crop.sell_price_per_liter or 0), 3)

    def _yield_multiplier(self, seed_yield_factors: SoilTypeValues | None) -> float:
        """
        Calculate the crop's yield multiplier on the farmland's soil, scaled by the seed plan's yield factors.

        :param seed_yield_factors: (SoilTypeValues | None) the seed plan's yield factor per soil type.
        :return: (float) the weighted yield multiplier, 1.0 with no yield potential or no matching soil.
        """
        if not self.crop.yield_potential:
            return 1.0

        potential = SoilTypeValues.model_validate(self.crop.yield_potential)
        factors = seed_yield_factors or SoilTypeValues()
        multipliers = SoilTypeValues(
            **{
                soil.value: potential.get(soil) * factors.get(soil, 1.0)
                for soil in SoilTypes
                if getattr(potential, soil.value) is not None
            }
        )
        average = self.soil.average(multipliers)
        return 1.0 if average is None else average

    @classmethod
    def _base_yield_increases(cls, base_yield: float, outstanding: frozenset[FlagKind]) -> float:
        """
        Calculate the yield bonuses from plowing, rolling, spraying and mulching.

        :param base_yield: (float) the base yield of the crop.
        :param outstanding: (frozenset[FlagKind]) flags still to do this season.
        :return: (float) the total bonus.
        """
        plowed_increase = cls._bonus(
            base_yield, FlagKind.PLOW not in outstanding, PLOWED_BONUS_PERCENT
        )
        rolled_increase = cls._bonus(
            base_yield, FlagKind.ROLL not in outstanding, ROLLED_BONUS_PERCENT
        )
        spray_increase = cls._bonus(
            base_yield, not ({FlagKind.SPRAY, FlagKind.WEED} & outstanding), WEEDS_BONUS_PERCENT
        )
        mulched_increase = base_yield * (MULCHED_BONUS_PERCENT / 100)
        return plowed_increase + rolled_increase + spray_increase + mulched_increase

    @staticmethod
    def estimate_harvest_income(
        harvest_value: float, seed_costs: float, fertilizer_costs: float
    ) -> float:
        """
        Estimate the harvest income after seed and fertilizer costs.

        :param harvest_value: (float) the estimated sale value of the harvest.
        :param seed_costs: (float) the estimated seed costs.
        :param fertilizer_costs: (float) the estimated fertilizer costs.
        :return: (float) the estimated harvest income, fixed to 3dp.
        """
        return round(harvest_value - seed_costs - fertilizer_costs, 3)

    @staticmethod
    def _bonus(base_yield: float, condition: bool, percent: float) -> float:
        """
        Calculate a percentage yield bonus if the condition is met.

        :param base_yield: (float) the base yield of the crop.
        :param condition: (bool) the condition to apply.
        :param percent: (float) the percentage bonus.
        :return: (float) the base yield increase, or 0 if false.
        """
        return base_yield * (percent / 100) if condition else 0
