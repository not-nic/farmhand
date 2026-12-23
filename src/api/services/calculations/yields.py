"""
Python module containing a Yield Calculator to estimate a crop's yield and income.
"""

from dataclasses import dataclass

from src.api.constants import FarmTypes, FertilizerStates, FertilizerTypes, SoilTypes
from src.api.core.db.models import Crop, Farmland
from src.api.core.logger import logger
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.flags import FlagKind
from src.api.services.calculations.game_values import (
    FERTILIZER_EFFECT_PERCENT,
    FERTILIZER_PRICE_PER_LITER,
    FERTILIZER_RATE_PER_SECOND,
    LIMED_BONUS_PERCENT,
    MULCHED_BONUS_PERCENT,
    PH_BONUS_THRESHOLDS,
    PLOWED_BONUS_PERCENT,
    ROLLED_BONUS_PERCENT,
    WEEDS_BONUS_PERCENT,
)


@dataclass(frozen=True)
class WeightedSum:
    """
    A value totalled across soil types, weighted by each soil type's share.
    """

    total: float
    share: float


def calculate_working_time(size: float, implement_width: float, working_speed: float) -> float:
    """
    Calculate the time taken to work a field, in seconds.

    :param size: (float) the size of the field, in hectares.
    :param implement_width: (float) the size of the implement, in metres.
    :param working_speed: (float) the working speed of the vehicle, in km/h.
    :return: (float) the time taken to work the field, in seconds.
    """
    field_area = size * 10_000
    speed_meters_per_s = (working_speed * 1000) / 3600
    coverage_rate = implement_width * speed_meters_per_s
    return field_area / coverage_rate


def calculate_fertilizer_usage_by_time(
    field_size: float,
    fertilizer_type: FertilizerTypes,
    working_speed: float = 24,
    implement_width: float = 36,
) -> float:
    """
    Calculate the base game fertilizer usage in litres.

    :param field_size: (float) the size of the field, in hectares.
    :param fertilizer_type: (FertilizerTypes) the type of fertilizer.
    :param working_speed: (float) the working speed of the vehicle, in km/h.
    :param implement_width: (float) the size of the implement, in metres.
    :return: (float) the fertilizer usage in litres.
    """
    if fertilizer_type not in FertilizerTypes:
        raise ValueError(f"Invalid fertilizer type. Expected: {list(FertilizerTypes)}")

    time_seconds = calculate_working_time(
        size=field_size, working_speed=working_speed, implement_width=implement_width
    )
    return (FERTILIZER_RATE_PER_SECOND[fertilizer_type] * time_seconds) * 1000


def get_fertilizer_effect(state: FertilizerStates) -> float:
    """
    Get the yield bonus for a base game fertilizer state.

    :param state: (FertilizerStates) the field's fertilizer state.
    :return: (float) the yield bonus percentage.
    """
    return FERTILIZER_EFFECT_PERCENT.get(state, 0.0)


def get_soil_type_expected_ph(soil_type: SoilTypes) -> tuple[tuple[float, int], ...]:
    """
    Get the expected pH level thresholds for a soil type.

    :param soil_type: (SoilTypes) the field's soil type.
    :return: (tuple[tuple[float, int], ...]) the expected pH level thresholds.
    """
    return PH_BONUS_THRESHOLDS.get(soil_type, ())


class YieldCalculator:
    """
    Calculates the expected yield, harvest value and fertiliser estimates
    for a crop on a farmland.
    """

    @staticmethod
    def calculate_yield(
        farmland: Farmland,
        crop: Crop,
        outstanding: frozenset[FlagKind] = frozenset(),
        seed_yield_factors: SoilTypeValues | None = None,
    ) -> float:
        """
        Calculate the expected yield for a crop on a farmland.

        :param farmland: (Farmland) the farmland to calculate the yield for.
        :param crop: (Crop) the crop to calculate the yield of.
        :param outstanding: (frozenset[FlagKind]) flags still to do this season.
        :param seed_yield_factors: (SoilTypeValues | None) the seed plan's yield factor per soil type.
        :return: (float) the expected yield.
        """
        base_yield = crop.yield_per_ha
        expected_yield_per_ha = base_yield + YieldCalculator._calculate_base_yield_increases(
            base_yield, outstanding
        )

        farm_type = farmland.farm.farm_type

        if farm_type == FarmTypes.BASE:
            expected_yield_per_ha += YieldCalculator._calculate_base_game_fertilization(
                base_yield=base_yield,
                fertilized_state=farmland.base_game_state.fertilized,
                limed=farmland.base_game_state.limed,
            )
        elif farm_type == FarmTypes.PRECISION_FARMING:
            yield_multiplier = YieldCalculator.yield_multiplier(
                crop, farmland.field_soil_types, seed_yield_factors
            )
            ph_bonus_percent = YieldCalculator._full_ph_bonus_percent(farmland.field_soil_types)
            expected_yield_per_ha = (expected_yield_per_ha * yield_multiplier) + (
                base_yield * (ph_bonus_percent / 100)
            )
        else:
            logger.error(
                "Farmland: %s - %s not found, cannot calculate yield.", farmland.id, farm_type
            )
            raise ValueError("Farm type not found.")

        logger.debug("Base Yield Per Ha: %s for Crop: %s", base_yield, crop.name)
        logger.debug("Improved Yield Per Ha: %s for Crop: %s", expected_yield_per_ha, crop.name)
        return farmland.field_size_ha * expected_yield_per_ha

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
    def estimate_harvest_value(farmland: Farmland, estimated_yield: float, crop: Crop) -> float:
        """
        Estimate the harvest's sale value.

        :param farmland: (Farmland) the farmland being estimated.
        :param estimated_yield: (float) the estimated yield of the farmland.
        :param crop: (Crop) the crop to value.
        :return: (float) the estimated harvest value, fixed to 3dp.
        """
        return round(estimated_yield * (crop.sell_price_per_liter or 0), 3)

    @staticmethod
    def calculate_fertilizer_usage(farmland: Farmland) -> float:
        """
        Calculate a base game farmland's solid fertilizer usage in litres.

        :param farmland: (Farmland) a farmland on a base game farm.
        :return: (float) fertilizer usage in litres.
        :raises ValueError: if the farmland's farm isn't a base game farm.
        """
        logger.debug("Calculating Fertilization on Farmland: %s (%s)", farmland.number, farmland.id)

        farm_type = farmland.farm.farm_type
        if farm_type != FarmTypes.BASE:
            logger.error(
                "Farmland: %s - %s is not a base game farm, cannot estimate fertilizer.",
                farmland.id,
                farm_type,
            )
            raise ValueError("Farm type not found.")

        return calculate_fertilizer_usage_by_time(
            field_size=farmland.field_size_ha,
            fertilizer_type=FertilizerTypes.SOLID,
        )

    @staticmethod
    def calculate_fertilizer_cost(
        fertilizer_usage: float, fertilizer_type: FertilizerTypes
    ) -> float:
        """
        Calculate the fertilizer cost for a farmland.

        :param fertilizer_usage: (float) the amount of fertilizer.
        :param fertilizer_type: (FertilizerTypes) the type of fertilizer.
        :return: (float) the price of the fertilizer.
        """
        cost_per_liter = FERTILIZER_PRICE_PER_LITER[fertilizer_type]
        return fertilizer_usage * cost_per_liter if cost_per_liter is not None else None

    @staticmethod
    def ph_level_to_percent(ph_level: float, soil_type: SoilTypes) -> int:
        """
        Calculate the pH yield bonus for a single soil type.

        :param ph_level: (float) the current pH level of the farmland.
        :param soil_type: (SoilTypes) the soil type to calculate the bonus for.
        :return: (int) the pH level bonus percentage.
        """
        logger.debug("pH Level: %s - Soil Type: %s", ph_level, soil_type)

        thresholds = get_soil_type_expected_ph(soil_type)
        max_threshold = thresholds[0][0]

        if ph_level > max_threshold:
            logger.debug(
                "pH Level: %s exceeds max threshold: %s, returning 0", ph_level, max_threshold
            )
            return 0

        for threshold, bonus in thresholds:
            if ph_level >= threshold:
                logger.debug(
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
        Calculate the farmland's pH yield bonus.

        :param ph_level: (float) the current pH level of the farmland.
        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :return: (float) the pH bonus percentage.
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

            weighted_total += YieldCalculator.ph_level_to_percent(ph_level, soil_type) * share
            total_share += share

        if total_share == 0:
            return 0.0

        return weighted_total / total_share

    @staticmethod
    def soil_yield_potential(crop: Crop, soil_types: dict[str, float] | None) -> float:
        """
        Calculate a crop's yield potential on the farmland's soil.

        :param crop: (Crop) the crop to get the yield potential for.
        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :return: (float) the weighted yield potential multiplier.
        """
        if not crop.yield_potential:
            return 1.0

        weighted = YieldCalculator._weighted_sum(crop.yield_potential, soil_types)

        if weighted.share == 0:
            return 1.0

        return weighted.total / weighted.share

    @staticmethod
    def yield_multiplier(
        crop: Crop,
        soil_types: dict[str, float] | None,
        seed_yield_factors: SoilTypeValues | None,
    ) -> float:
        """
        Calculate a Precision Farming farmland's yield multiplier.

        :param crop: (Crop) the crop to get the yield potential for.
        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :param seed_yield_factors: (SoilTypeValues | None) the seed plan's yield factor per soil type.
        :return: (float) the weighted yield multiplier.
        """
        if seed_yield_factors is None or not crop.yield_potential:
            return YieldCalculator.soil_yield_potential(crop, soil_types)

        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in (soil_types or {}).items():
            if share <= 0 or soil_type_key not in crop.yield_potential:
                continue

            factor = getattr(seed_yield_factors, soil_type_key, None)
            factor = factor if factor is not None else 1.0
            weighted_total += crop.yield_potential[soil_type_key] * factor * share
            total_share += share

        if total_share == 0:
            return 1.0

        return weighted_total / total_share

    @staticmethod
    def target_ph(soil_types: dict[str, float] | None) -> float | None:
        """
        Calculate the farmland's optimal pH.

        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :return: (float | None) the optimal pH, or None if unknown.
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
    def _calculate_base_yield_increases(
        base_yield: float, outstanding: frozenset[FlagKind]
    ) -> float:
        """
        Calculate the yield bonuses from plowing, rolling, spraying and mulching.

        :param base_yield: (float) the base yield of the crop.
        :param outstanding: (frozenset[FlagKind]) flags still to do this season.
        :return: (float) the total bonus.
        """
        plowed_increase = YieldCalculator._calculate_bonus(
            base_yield, FlagKind.PLOW not in outstanding, PLOWED_BONUS_PERCENT
        )
        rolled_increase = YieldCalculator._calculate_bonus(
            base_yield, FlagKind.ROLL not in outstanding, ROLLED_BONUS_PERCENT
        )
        spray_increase = YieldCalculator._calculate_bonus(
            base_yield, not ({FlagKind.SPRAY, FlagKind.WEED} & outstanding), WEEDS_BONUS_PERCENT
        )
        mulched_increase = base_yield * (MULCHED_BONUS_PERCENT / 100)
        return plowed_increase + rolled_increase + spray_increase + mulched_increase

    @staticmethod
    def _calculate_base_game_fertilization(
        base_yield: float, fertilized_state: FertilizerStates, limed: bool
    ) -> float:
        """
        Calculate the yield bonuses from fertilizing and liming.

        :param base_yield: (float) the base yield of the crop.
        :param fertilized_state: (FertilizerStates) the farmland's fertilizer state.
        :param limed: (bool) whether the farmland is limed.
        :return: (float) the total bonus.
        """
        fertilizer_increase = base_yield * (get_fertilizer_effect(fertilized_state) / 100)
        limed_increase = YieldCalculator._calculate_bonus(base_yield, limed, LIMED_BONUS_PERCENT)
        return fertilizer_increase + limed_increase

    @staticmethod
    def _calculate_bonus(base_yield: float, condition: bool, factor: float) -> float:
        """
        Calculate a percentage yield bonus if the condition is met.

        :param base_yield: (float) the base yield of the crop.
        :param condition: (bool) the condition to apply.
        :param factor: (float) the percentage bonus (e.g. PLOWED_BONUS_PERCENT).
        :return: (float) the base yield increase, or 0 if false.
        """
        return base_yield * (factor / 100) if condition else 0

    @staticmethod
    def _full_ph_bonus_percent(soil_types: dict[str, float] | None) -> float:
        """
        Calculate the pH yield bonus if every soil type were at its ideal pH.

        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :return: (float) the pH bonus percentage.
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
            weighted_total += YieldCalculator.ph_level_to_percent(optimal_ph, soil_type) * share
            total_share += share

        if total_share == 0:
            return 0.0

        return weighted_total / total_share

    @staticmethod
    def _weighted_sum(
        values_by_soil: dict[str, float], soil_types: dict[str, float] | None
    ) -> WeightedSum:
        """
        Sum values per soil type, weighted by each soil type's share.

        :param values_by_soil: (dict[str, float]) a value per soil type.
        :param soil_types: (dict[str, float] | None) the farmland's soil types.
        :return: (WeightedSum) the weighted total and share.
        """
        weighted_total = 0.0
        total_share = 0.0

        for soil_type_key, share in (soil_types or {}).items():
            if share <= 0 or soil_type_key not in values_by_soil:
                continue

            weighted_total += values_by_soil[soil_type_key] * share
            total_share += share

        return WeightedSum(total=weighted_total, share=total_share)
