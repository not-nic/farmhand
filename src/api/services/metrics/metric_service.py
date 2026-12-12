"""
Metric Service Module for calculating and managing costs that are associated with farmlands and farms.
"""

from sqlalchemy.orm import Session

from src.api.constants import (
    FarmTypes,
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
        Build yield, harvest value, seed, fertilizer and income estimates for a crop on a farmland.
        :param farmland: the farmland to estimate for.
        :param crop: the crop to estimate for.
        :return: (MetricsResponseModel) the combined estimates.
        """
        estimated_yield = await self.calculate_yield(farmland, crop)
        estimated_harvest_value = await self.estimate_harvest_value(farmland, estimated_yield, crop)

        seed_usage = await self.calculate_seed_usage(farmland, crop)
        seed_costs = self.estimate_seed_costs(seed_usage)

        fertilizer_usage = await self.calculate_fertilizer_usage(farmland, crop)
        fertilizer_costs = self.calculate_fertilizer_cost(fertilizer_usage, FertilizerTypes.SOLID)

        target_nitrogen_kg_ha = None
        target_ph = None
        if farmland.farm.farm_type == FarmTypes.PRECISION_FARMING:
            target_nitrogen_kg_ha = self.target_nitrogen(crop, farmland.field_soil_types)
            target_ph = self.target_ph(farmland.field_soil_types)

        return MetricsResponseModel(
            estimated_yield=PotentialYieldModel(
                potential_yield=estimated_yield, harvest_value=estimated_harvest_value
            ),
            estimated_seed_usage=SeedUsageModel(seed_usage=seed_usage, seed_costs=seed_costs),
            estimated_fertilizer_usage=FertilizerUsageModel(
                fertilizer_usage=fertilizer_usage, fertilizer_costs=fertilizer_costs
            ),
            estimated_harvest_income=self.estimate_harvest_income(
                estimated_harvest_value, seed_costs, fertilizer_costs
            ),
            target_nitrogen_kg_ha=target_nitrogen_kg_ha,
            target_ph=target_ph,
        )

    async def calculate_yield(self, farmland: Farmland, crop: Crop) -> float:
        """
        Calculate the expected yield for a crop on a farmland based on its size, soil
        composition, work state, and the owning farm's type (base game or precision farming).

        Precision farming farmlands assume the correct rate is always applied: yield is
        scaled by the soil-weighted yield potential, and the pH bonus is the full bonus
        for each soil type's own optimal pH.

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
            yield_potential = self.soil_yield_potential(crop, farmland.field_soil_types)
            ph_bonus_percent = self._full_ph_bonus_percent(farmland.field_soil_types)
            expected_yield_per_ha = (expected_yield_per_ha * yield_potential) + (
                base_yield * (ph_bonus_percent / 100)
            )
        else:
            logger.error(
                "Farmland: %s - %s not found, cannot calculate yield.", farmland.id, farm_type
            )
            raise ValueError("Farm type not found.")

        logger.info("Base Yield Per Ha: %s for Crop: %s", base_yield, crop.name)
        logger.info("Improved Yield Per Ha: %s for Crop: %s", expected_yield_per_ha, crop.name)
        return farmland.field_size_ha * expected_yield_per_ha

    @staticmethod
    def estimate_harvest_income(
        harvest_value: float, seed_costs: float, fertilizer_costs: float
    ) -> float:
        """
        Estimate the harvest income after seed and fertilizer costs.
        :param harvest_value: the estimated sale value of the harvest.
        :param seed_costs: the estimated seed costs.
        :param fertilizer_costs: the estimated fertilizer costs.
        :return: (float) the estimated harvest income, fixed to 3dp.
        """
        return round(harvest_value - seed_costs - fertilizer_costs, 3)

    async def estimate_harvest_value(
        self, farmland: Farmland, estimated_yield: float, crop: Crop
    ) -> float:
        """
        Estimate the harvest's sale value from the yield and the crop's difficulty-adjusted price.
        :param farmland: The farmland being estimated.
        :param estimated_yield: The estimated yield of the farmland.
        :param crop: The crop to value.
        :return: (float) of the estimated harvest value, fixed to 3dp.
        """
        return round(estimated_yield * (crop.sell_price_per_liter or 0), 3)

    async def calculate_seed_usage(self, farmland: Farmland, crop: Crop) -> float:
        """
        Estimate the amount of seeds required to plant a specific crop on a farmland.
        :param farmland: the current farmland to check the usage of.
        :param crop: the crop to estimate seed usage for.
        :return: float of the amount of seeds needed
        """
        return farmland.field_size_ha * crop.seed_liters_per_ha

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
    async def calculate_fertilizer_usage(farmland: Farmland, crop: Crop) -> float:
        """
        Calculate fertilizer usage (litres) for base game or precision farming farmlands.

        Base Game: Uses working speed and implement width, returns 'SOLID' fertilizer usage.
        Precision Farming: Uses the crop's soil-weighted target nitrogen (kg/ha), assuming
        the correct rate is always applied.

        Results should match if both farmland stats are identical.

        :param farmland: The current farmland.
        :param crop: The crop to get the target nitrogen rate for (precision farming only).
        :return: Fertilizer usage in litres (float).
        """
        logger.info("Calculating Fertilization on Farmland: %s (%s)", farmland.number, farmland.id)

        farm_type = farmland.farm.farm_type

        if farm_type == FarmTypes.BASE:
            return calculate_fertilizer_usage_by_time(
                field_size=farmland.field_size_ha,
                fertilizer_type=FertilizerTypes.SOLID,
            )
        elif farm_type == FarmTypes.PRECISION_FARMING:
            target_nitrogen_kg_ha = MetricService.target_nitrogen(crop, farmland.field_soil_types)
            total_fertilizer_kg = calculate_fertilizer_kg(
                rate=target_nitrogen_kg_ha,
                field_size=farmland.field_size_ha,
            )
            return total_fertilizer_kg / FSData.SOLID_FERTILIZER_DENSITY.value
        else:
            logger.error(
                "Farmland: %s - %s not found, cannot estimate fertilizer.",
                farmland.id,
                farm_type,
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
    def ph_level_to_percent(ph_level: float, soil_type: SoilTypes) -> int:
        """
        Calculate the pH yield bonus for a single soil type.
        :param ph_level: the current pH level of the farmland.
        :param soil_type: the soil type to calculate the bonus for.
        :return: (int) of the pH level bonus percentage.
        """
        # create a dict of the soil type expected pH levels.
        logger.info("pH Level: %s - Soil Type: %s", ph_level, soil_type)

        # Get the bonus thresholds for the given soil type
        thresholds = get_soil_type_expected_ph(soil_type)
        max_threshold = thresholds[0][0]

        if ph_level > max_threshold:
            logger.info(
                "pH Level: %s exceeds max threshold: %s, returning 0", ph_level, max_threshold
            )
            return 0

        # iterate over each threshold and bonus and check the pH level is within a threshold
        # and apply its bonus.
        for threshold, bonus in thresholds:
            if ph_level >= threshold:
                logger.info(
                    "Calculating percentage bonus for pH Level: %s/%s = %s%%",
                    ph_level,
                    threshold,
                    bonus,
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
                logger.debug("Ignoring unknown soil type key: '%s'", soil_type_key)
                continue

            weighted_total += MetricService.ph_level_to_percent(ph_level, soil_type) * share
            total_share += share

        if total_share == 0:
            return 0.0

        return weighted_total / total_share

    @staticmethod
    def _full_ph_bonus_percent(soil_types: dict[str, float] | None) -> float:
        """
        Calculate the pH yield bonus assuming each soil type is at its own
        optimal pH, weighted by its share of the farmland.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (float) the weighted full pH bonus percentage, or 0 if no valid soil types.
        """
        if not soil_types:
            return 0.0

        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in soil_types.items():
            if share <= 0:
                continue

            try:
                soil_type = SoilTypes(soil_type_key)
            except ValueError:
                continue

            thresholds = get_soil_type_expected_ph(soil_type)
            if not thresholds:
                continue

            optimal_ph = thresholds[0][0]
            weighted_total += MetricService.ph_level_to_percent(optimal_ph, soil_type) * share
            total_share += share

        if total_share == 0:
            return 0.0

        return weighted_total / total_share

    @staticmethod
    def target_nitrogen(crop: Crop, soil_types: dict[str, float] | None) -> float | None:
        """
        Calculate the soil-weighted target nitrogen (kg/ha) for a crop, ignoring
        unknown soil type keys. Falls back to the crop's 'nitrogen_per_kg_ha'
        when the crop has no Precision Farming targets, or none of the given
        soil types are recognised.
        :param crop: the crop to get the target nitrogen for.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (float) the weighted target nitrogen, or None if neither is available.
        """
        if not crop.nitrogen_targets:
            return crop.nitrogen_per_kg_ha

        weighted_total, total_share = MetricService._weighted_sum(crop.nitrogen_targets, soil_types)

        if total_share == 0:
            return crop.nitrogen_per_kg_ha

        return weighted_total / total_share

    @staticmethod
    def soil_yield_potential(crop: Crop, soil_types: dict[str, float] | None) -> float:
        """
        Calculate the soil-weighted yield potential multiplier for a crop,
        ignoring unknown soil type keys. Falls back to 1.0 when the crop has
        no Precision Farming yield potentials, or none of the given soil
        types are recognised.
        :param crop: the crop to get the yield potential for.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (float) the weighted yield potential multiplier.
        """
        if not crop.yield_potential:
            return 1.0

        weighted_total, total_share = MetricService._weighted_sum(crop.yield_potential, soil_types)

        if total_share == 0:
            return 1.0

        return weighted_total / total_share

    @staticmethod
    def target_ph(soil_types: dict[str, float] | None) -> float | None:
        """
        Calculate the soil-weighted optimal pH level, ignoring unknown soil
        type keys.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (float) the weighted optimal pH, or None if no known soil types.
        """
        if not soil_types:
            return None

        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in soil_types.items():
            if share <= 0:
                continue

            try:
                soil_type = SoilTypes(soil_type_key)
            except ValueError:
                continue

            thresholds = get_soil_type_expected_ph(soil_type)
            if not thresholds:
                continue

            weighted_total += thresholds[0][0] * share
            total_share += share

        if total_share == 0:
            return None

        return weighted_total / total_share

    @staticmethod
    def _weighted_sum(
        values_by_soil: dict[str, float], soil_types: dict[str, float] | None
    ) -> tuple[float, float]:
        """
        Sum values keyed by soil type, weighted by each soil type's share,
        ignoring soil types not present in 'values_by_soil'.
        :param values_by_soil: a value (e.g. a target or potential) per soil type.
        :param soil_types: the farmland's soil type percentage distribution.
        :return: (tuple) the weighted total and the total share it was weighted over.
        """
        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in (soil_types or {}).items():
            if share <= 0 or soil_type_key not in values_by_soil:
                continue

            weighted_total += values_by_soil[soil_type_key] * share
            total_share += share

        return weighted_total, total_share
