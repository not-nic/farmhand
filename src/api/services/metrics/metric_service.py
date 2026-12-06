"""
Metric Service Module for calculating and managing costs that are associated with farmlands and farms.
"""

from sqlalchemy.orm import Session

from src.api.constants import (
    FarmTypes,
    FertilizerEffect,
    FertilizerStates,
    FertilizerTypes,
    FSData,
    SoilTypes,
    WeedStates,
)
from src.api.core.db.models import Crop, Farmland
from src.api.core.logger import logger
from src.api.core.schema.farmlands.metrics import (
    FertilizerUsageModel,
    MetricsResponseModel,
    PotentialYieldModel,
    SeedUsageModel,
)
from src.api.services.metrics.utils import (
    calculate_fertilizer_kg,
    calculate_fertilizer_usage_by_time,
    get_fertilizer_effect,
    get_soil_type_expected_ph,
)


class MetricService:
    """
    Metrics Service:

    This service is responsible for calculating yield, costs and other number-based stats relating
    to a farm and its farmlands, but could be expanded to handle other numeric values / calculations.
    """

    def __init__(self, db: Session):
        self.db = db

    async def build_estimates(self, farmland: Farmland, crop: Crop) -> MetricsResponseModel:
        """
        Build yield, profit, seed and fertilizer estimates for a crop on a farmland.
        :param farmland: the farmland to estimate for.
        :param crop: the crop to estimate for.
        :return: (MetricsResponseModel) the combined estimates.
        """
        estimated_yield = await self.calculate_yield(farmland, crop)
        estimated_profit = await self.estimate_profit(farmland, estimated_yield, crop)

        seed_usage = await self.calculate_seed_usage(farmland, crop)
        seed_costs = self.estimate_seed_costs(seed_usage)

        fertilizer_usage = await self.calculate_fertilizer_usage(farmland)
        fertilizer_costs = self.calculate_fertilizer_cost(fertilizer_usage, FertilizerTypes.SOLID)

        return MetricsResponseModel(
            estimated_yield=PotentialYieldModel(
                potential_yield=estimated_yield, potential_profit=estimated_profit
            ),
            estimated_seed_usage=SeedUsageModel(seed_usage=seed_usage, seed_costs=seed_costs),
            estimated_fertilizer_usage=FertilizerUsageModel(
                fertilizer_usage=fertilizer_usage, fertilizer_costs=fertilizer_costs
            ),
        )

    async def calculate_yield(self, farmland: Farmland, crop: Crop) -> float:
        """
        Calculate the expected yield for a crop on a farmland based on its size, soil
        composition, work state, and the owning farm's type (base game or precision farming).
        :param farmland: the farmland to calculate the yield for.
        :param crop: the crop to calculate the yield of.
        :return: (float) of the expected yield
        """
        base_yield = crop.yield_per_ha
        expected_yield_per_ha = base_yield + self._calculate_base_yield_increases(
            base_yield, farmland
        )

        farm_type = farmland.farm.farm_type

        if farm_type == FarmTypes.BASE:
            expected_yield_per_ha += self._calculate_base_game_fertilization(
                base_yield=base_yield,
                fertilized_state=farmland.base_game_state.fertilized.name,
                limed=farmland.base_game_state.limed,
            )
        elif farm_type == FarmTypes.PRECISION_FARMING:
            expected_yield_per_ha += self._calculate_precision_farming_fertilization(
                base_yield=base_yield,
                nitrogen_level=farmland.precision_state.nitrogen_level,
                ph_level=farmland.precision_state.ph_level,
                soil_types=farmland.soil_types,
                crop=crop,
            )
        else:
            logger.error(
                f"Farmland: {farmland.id} - {farm_type} not found, cannot calculate yield."
            )
            raise ValueError("Farm type not found.")

        logger.info(f"Base Yield Per Ha: {base_yield} for Crop: {crop.type}")
        logger.info(f"Improved Yield Per Ha: {expected_yield_per_ha} for Crop: {crop.type}")
        return float(farmland.size_ha) * expected_yield_per_ha

    async def estimate_profit(
        self, farmland: Farmland, estimated_yield: float, crop: Crop
    ) -> float:
        """
        Estimate the profit for the crop on a farmland from the estimated yield and the
        owning farm's difficulty.
        :param farmland: the farmland to get the farm's difficulty from.
        :param estimated_yield: the estimated yield of the farmland.
        :param crop: the crop to estimate profit for.
        :return: (float) of the estimated profit, fixed to 3dp.
        """
        difficulty = farmland.farm.difficulty.multiplier
        return round((estimated_yield * crop.price) * difficulty, 3)

    async def calculate_seed_usage(self, farmland: Farmland, crop: Crop) -> float:
        """
        Estimate the amount of seeds required to plant a specific crop on a farmland.
        :param farmland: the current farmland to check the usage of.
        :param crop: the crop to estimate seed usage for.
        :return: float of the amount of seeds needed
        """
        return float(farmland.size_ha) * crop.seeds_per_ha

    @staticmethod
    def estimate_seed_costs(seed_usage: float) -> float:
        """
        Estimate the seed costs for a farmland by multiplying the seed usage
        by the seed price (£1.26).
        :param seed_usage: estimated seed usage on a particular farmland.
        :return: (float) the cost to seed a farmland.
        """
        return seed_usage * FSData.BASE_SEED_PRICE.value

    @staticmethod
    async def calculate_fertilizer_usage(farmland: Farmland) -> float:
        """
        Calculate fertilizer usage (litres) for base game or precision farming farmlands.

        Base Game: Uses working speed and implement width, returns 'SOLID' fertilizer usage.
        Precision Farming: Uses 'SOLID' fertilizer density.

        Results should match if both farmland stats are identical.

        :param farmland: The current farmland.
        :return: Fertilizer usage in litres (float).
        """
        logger.info(f"Calculating Fertilization on Farmland: {farmland.number} ({farmland.id})")

        farm_type = farmland.farm.farm_type

        if farm_type == FarmTypes.BASE:
            return calculate_fertilizer_usage_by_time(
                field_size=float(farmland.size_ha),
                fertilizer_type=FertilizerTypes.SOLID,
            )
        elif farm_type == FarmTypes.PRECISION_FARMING:
            total_fertilizer_kg = calculate_fertilizer_kg(
                rate=farmland.precision_state.nitrogen_level,
                field_size=float(farmland.size_ha),
            )
            return total_fertilizer_kg / FSData.SOLID_FERTILIZER_DENSITY.value
        else:
            logger.error(
                f"Farmland: {farmland.id} - {farm_type} not found, cannot estimate fertilizer."
            )
            raise ValueError("Farm type not found.")

    @staticmethod
    def calculate_fertilizer_cost(
        fertilizer_usage: float, fertilizer_type: FertilizerTypes
    ) -> float:
        """
        Calculate the fertilizer costs for a farmland by multiplying the usage in litres
        by the base fertilizer price.
        :param fertilizer_usage: the amount of fertilizer
        :param fertilizer_type: the type of fertilizer to calculate against.
        :return: (float) the price of the fertilizer.
        """
        costs = {
            FertilizerTypes.SOLID: FSData.BASE_SOLID_FERTILIZER_PRICE.value,
            FertilizerTypes.LIQUID: FSData.BASE_LIQUID_FERTILIZER_PRICE.value,
        }

        cost_per_liter = costs[fertilizer_type]
        return fertilizer_usage * cost_per_liter if cost_per_liter is not None else None

    def _calculate_base_yield_increases(self, base_yield: float, farmland: Farmland) -> float:
        """
        Calculates the base yield increases that both farm types share such as,
        plowed, rolled, mulched, weeded.
        :param base_yield: the base yield of the crop to calculate increases against.
        :param farmland: the farmland to get stats from.
        :return: float of the total 'base' increases.
        """
        plowed_increase = self._calculate_bonus(base_yield, farmland.plowed, FSData.PLOWED.value)
        rolled_increase = self._calculate_bonus(base_yield, farmland.rolled, FSData.ROLLED.value)
        mulched_increase = self._calculate_bonus(base_yield, farmland.mulched, FSData.MULCHED.value)
        weeds_increase = self._calculate_bonus(
            base_yield,
            farmland.weeds in [WeedStates.NO_WEEDS, WeedStates.SPRAYED_WEEDS],
            FSData.WEEDS.value,
        )
        return plowed_increase + rolled_increase + mulched_increase + weeds_increase

    def _calculate_base_game_fertilization(
        self, base_yield: float, fertilized_state: FertilizerStates, limed: bool
    ) -> float:
        """
        Calculates the yield increases for a base game farmland values (fertilized and limed).
        :param base_yield: the base yield of the crop.
        :param fertilized_state: the amount of fertilizer on the farmland
        :param limed: bool if the farmland is limed
        :return: (float) of the base game farmland increases.
        """
        fertilizer_increase = base_yield * (get_fertilizer_effect(fertilized_state) / 100)
        limed_increase = self._calculate_bonus(base_yield, limed, FSData.LIMED.value)
        return fertilizer_increase + limed_increase

    def _calculate_precision_farming_fertilization(
        self,
        base_yield: float,
        nitrogen_level: int,
        ph_level: float,
        soil_types: dict[str, float] | None,
        crop: Crop,
    ) -> float:
        """
        Calculates the yield increases for a precision farming farmland (nitrogen level,
        ph level, soil composition).
        :param base_yield: the base yield of the crop.
        :param nitrogen_level: the farmland's nitrogen level
        :param ph_level: the farmland's pH level
        :param soil_types: the farmland's soil type percentage distribution.
        :param crop: the crop to get its perfect nitrogen level from.
        :return: (float) of the precision farming farmland increases.
        """
        nitrogen_level_increase = base_yield * (
            self.nitrogen_level_to_percent(nitrogen_level, crop.nitrogen_per_kg_ha) / 100
        )

        ph_increase = base_yield * (self.weighted_ph_bonus_percent(ph_level, soil_types) / 100)

        return nitrogen_level_increase + ph_increase

    @staticmethod
    def _calculate_bonus(base_yield: float, condition: bool, factor: float) -> float:
        """
        Calculate the percentage bonus that should be applied to a farmland value based on the
        FSData Enum stat and condition, i.e. 'PLOWED' & farmland.plowed
        :param base_yield: the base yield of the crop.
        :param condition: the condition to apply i.e. boolean / in etc.
        :param factor: the Enum stat (PLOWED.value which == % bonus).
        :return: (float) of the base yield increase or 0 if false.
        """
        return base_yield * (factor / 100) if condition else 0

    @staticmethod
    def nitrogen_level_to_percent(nitrogen_level: int, crop_required_nitrogen: int) -> float:
        """
        Function to convert a nitrogen level into its 'fertilizer' percent
        and apply penalties for too little and too high nitrogen.
        :param nitrogen_level: the nitrogen level of the farmland
        :param crop_required_nitrogen: the required nitrogen for a given crop.
        :return: (float) the percentage of fertilizer to apply to a farmland (max 45%).
        """
        logger.info(
            f"Nitrogen Level: {nitrogen_level} - Crop Perfect Nitrogen: {crop_required_nitrogen}"
        )

        # catch edge cases for grass, oil seed and soybeans that have a 0kg/ha perfect nitrogen
        if crop_required_nitrogen == 0 or crop_required_nitrogen is None:
            return FertilizerEffect.FULLY_FERTILIZED.value

        # Calculate the percentage when the nitrogen level is less than or equal to the perfect nitrogen level
        if nitrogen_level <= crop_required_nitrogen:
            logger.info(
                "Nitrogen level is less than or equal to crops returning up to a 45% percentage (max)"
            )
            nitrogen_percentage = (
                nitrogen_level / crop_required_nitrogen
            ) * FertilizerEffect.FULLY_FERTILIZED.value
        else:
            # Apply a penalty if the nitrogen level is greater than the perfect nitrogen level
            # Unsure exactly how this calculated in game (will likely need to revisit when PF comes out for FS25)
            logger.info("Nitrogen level is greater than required nitrogen, applying reduction")
            excess = nitrogen_level / crop_required_nitrogen
            nitrogen_percentage = FertilizerEffect.FULLY_FERTILIZED.value / excess

        return max(nitrogen_percentage, 0)

    @staticmethod
    def ph_level_to_percent(ph_level: float, soil_type: SoilTypes) -> int:
        """
        Calculate the pH yield bonus for a single soil type.
        :param ph_level: the current pH level of the farmland.
        :param soil_type: the soil type to calculate the bonus for.
        :return: (int) of the pH level bonus percentage.
        """
        # create a dict of the soil type expected pH levels.
        logger.info(f"pH Level: {ph_level} - Soil Type: {soil_type}")

        # Get the bonus thresholds for the given soil type
        thresholds = get_soil_type_expected_ph(soil_type)
        max_threshold = thresholds[0][0]

        if ph_level > max_threshold:
            logger.info(f"pH Level: {ph_level} exceeds max threshold: {max_threshold}, returning 0")
            return 0

        # iterate over each threshold and bonus and check the pH level is within a threshold
        # and apply its bonus.
        for threshold, bonus in thresholds:
            if ph_level >= threshold:
                logger.info(
                    f"Calculating percentage bonus for pH Level: {ph_level}/{threshold} = {bonus}%"
                )
                return bonus

        return 0

    @staticmethod
    def weighted_ph_bonus_percent(ph_level: float, soil_types: dict[str, float] | None) -> float:
        """
        Calculate the pH yield bonus weighted by each soil type's share of the farmland.
        :param ph_level: the current pH level of the farmland.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (float) the weighted average pH bonus percentage, or 0 if no valid soil types.
        """
        if not soil_types:
            logger.debug("No soil_types distribution available for farmland, applying no pH bonus.")
            return 0.0

        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in soil_types.items():
            if share <= 0:
                continue

            try:
                soil_type = SoilTypes(soil_type_key)
            except ValueError:
                logger.debug(f"Ignoring unknown soil type key: '{soil_type_key}'")
                continue

            weighted_total += MetricService.ph_level_to_percent(ph_level, soil_type) * share
            total_share += share

        if total_share == 0:
            return 0.0

        return weighted_total / total_share
