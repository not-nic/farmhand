"""
Yield calculator unit tests, ported from the former MetricService tests.
"""

import pytest

from src.api.constants import Difficulty, FertilizerTypes, SoilTypes
from src.api.services.calculations.flags import FlagKind
from src.api.services.calculations.game_values import FERTILIZER_PRICE_PER_LITER
from src.api.services.calculations.yields import (
    YieldCalculator,
    calculate_fertilizer_usage_by_time,
)


@pytest.mark.usefixtures("db", "unit_test_user")
class TestYieldCalculator:
    @pytest.fixture
    def valid_crop(self, farm_crops):
        """Fixture of a normal valid crop (Wheat)."""
        return next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

    @pytest.fixture
    def edge_case_crop(self, farm_crops):
        """Fixture of an edge case crop (one with 0 base yield / 0 nitrogen)."""
        return next(crop for crop in farm_crops if crop.fruit_type == "OILSEEDRADISH")

    def test_calculate_yield_on_base_game_farmland(self, base_game_farmland, valid_crop):
        """
        Test that yield can be calculated on a base game farmland and
        return the expected results, using a hand-computed yield
        improvement value instead of recalculating it.

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        """
        actual_yield = YieldCalculator.calculate_yield(base_game_farmland, valid_crop)

        yield_improvement_value = 17800.0
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_drops_by_the_plow_bonus_when_plow_is_outstanding(
        self, base_game_farmland, valid_crop
    ):
        """
        Test that the plow bonus (15%) isn't counted when the plow flag is
        outstanding, dropping the expected yield from 17800 to 16465 per
        ha (17800 - (8900 * 0.15)).

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        """
        actual_yield = YieldCalculator.calculate_yield(
            base_game_farmland, valid_crop, frozenset({FlagKind.PLOW})
        )

        yield_improvement_value = 16465.0
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_still_counts_the_mulch_bonus_when_everything_else_is_outstanding(
        self, base_game_farmland, valid_crop
    ):
        """
        Test that the mulch bonus (2.5%) always counts, even when the
        plow, roll and spray flags are all outstanding: 8900 base + 222.5
        mulch + 5340 base game fertilization (45% fertilized + 15% limed)
        = 14462.5 per ha. An organic farmland's weed flag drops the same
        bonus as spray.

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        """
        outstanding = frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.SPRAY})
        actual_yield = YieldCalculator.calculate_yield(base_game_farmland, valid_crop, outstanding)

        yield_improvement_value = 14462.5
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

        weed_outstanding = frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.WEED})
        weed_yield = YieldCalculator.calculate_yield(base_game_farmland, valid_crop, weed_outstanding)

        assert weed_yield == expected_yield

    def test_calculate_yield_on_precision_farming_farmland(
        self, precision_farming_farmland, valid_crop
    ):
        """
        Test that yield can be calculated on a precision farming farmland,
        assuming the correct nitrogen/pH rate is always applied: the base
        increases (12460) are scaled by the soil's yield potential (1.0
        for 100% sandy_loam) and the full pH bonus for sandy_loam's own
        optimal pH (15%) is added: 12460 * 1.0 + 8900 * 0.15 = 13795.

        :param precision_farming_farmland: (Farmland) farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        """
        actual_yield = YieldCalculator.calculate_yield(precision_farming_farmland, valid_crop)

        yield_improvement_value = 13795.0
        expected_yield = float(precision_farming_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_on_precision_farming_farmland_with_edge_case_crop(
        self, precision_farming_farmland, edge_case_crop
    ):
        """
        Test that yield can be calculated on a precision farming farmland
        and return 0 for edge case crops.

        :param precision_farming_farmland: (Farmland) farmland fixture
        :param edge_case_crop: (Crop) edge case crop fixture
        """
        actual_yield = YieldCalculator.calculate_yield(precision_farming_farmland, edge_case_crop)

        assert actual_yield == 0

    @pytest.mark.parametrize(
        "difficulty, expected_multiplier",
        [
            (Difficulty.EASY, Difficulty.EASY.multiplier),
            (Difficulty.MEDIUM, Difficulty.MEDIUM.multiplier),
            (Difficulty.HARD, Difficulty.HARD.multiplier),
        ],
    )
    def test_estimate_harvest_value_with_difficulties(
        self, farm, base_game_farmland, valid_crop, difficulty, expected_multiplier
    ):
        """
        Test estimating the harvest value for a farmland with farm
        difficulty levels.

        :param farm: (Farm) the farm object
        :param base_game_farmland: (Farmland) base game farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        :param difficulty: (Difficulty) the difficulty level for the test
        :param expected_multiplier: (float) the expected multiplier based on difficulty
        """
        farm.difficulty = difficulty

        farmland_yield = YieldCalculator.calculate_yield(base_game_farmland, valid_crop)
        actual_value = YieldCalculator.estimate_harvest_value(
            base_game_farmland, farmland_yield, valid_crop
        )

        expected_value = (farmland_yield * valid_crop.price_per_liter) * expected_multiplier

        assert actual_value == expected_value

    def test_calculate_base_game_fertilizer_usage(self, base_game_farmland):
        """
        Test calculating the fertilizer usage on a base game farmland, by
        calculating the size of the fixture's farmland against the base
        'SOLID' fertilizer type.

        :param base_game_farmland: (Farmland) base game farmland fixture
        """
        result = YieldCalculator.calculate_fertilizer_usage(base_game_farmland)
        expected_result = calculate_fertilizer_usage_by_time(
            field_size=float(base_game_farmland.size_ha),
            fertilizer_type=FertilizerTypes.SOLID,
        )

        assert result == expected_result

    def test_calculate_fertilizer_usage_on_a_precision_farming_farmland_raises(
        self, precision_farming_farmland
    ):
        """
        Test that calculating fertilizer usage on a Precision Farming
        farmland raises, since its fertiliser usage now comes from the
        farmland's nitrogen plan instead (EstimateService.build_estimates).

        :param precision_farming_farmland: (Farmland) the farmland fixture
        """
        with pytest.raises(ValueError, match="Farm type not found."):
            YieldCalculator.calculate_fertilizer_usage(precision_farming_farmland)

    def test_calculate_fertilizer_cost(self, base_game_farmland):
        """
        Test that when calculating the cost to fertilize a farmland it
        matches the calculation of 'fertilizer' * BASE_FERTILIZER_PRICE (1.92).

        :param base_game_farmland: (Farmland) base game farmland fixture
        """
        fertilizer = YieldCalculator.calculate_fertilizer_usage(base_game_farmland)

        result = YieldCalculator.calculate_fertilizer_cost(
            fertilizer_usage=fertilizer, fertilizer_type=FertilizerTypes.SOLID
        )

        assert result == fertilizer * FERTILIZER_PRICE_PER_LITER[FertilizerTypes.SOLID]

    def test_fertilizer_usage_by_time_with_invalid_fertilizer_type(self, base_game_farmland):
        """
        Test calculating the fertilizer usage with an invalid fertilizer type.

        :param base_game_farmland: (Farmland) the farmland fixture
        """
        with pytest.raises(ValueError, match="Invalid fertilizer type. Expected: "):
            calculate_fertilizer_usage_by_time(
                field_size=float(base_game_farmland.size_ha),
                fertilizer_type="invalid-type",
            )

    def test_weighted_ph_bonus_percent_with_a_single_soil_matches_ph_level_to_percent(self):
        """
        Test that a single soil type at 100% share gives the same result
        as calling ph_level_to_percent directly for that soil type.
        """
        ph_level = 6.500

        expected = YieldCalculator.ph_level_to_percent(ph_level, SoilTypes.SANDY_LOAM)
        result = YieldCalculator.weighted_ph_bonus_percent(ph_level, {"sandy_loam": 100.0})

        assert result == expected

    def test_weighted_ph_bonus_percent_with_a_mixed_soil_split(self):
        """
        Test that a mixed soil composition gives the weighted average of
        each soil type's pH bonus, checked against a hand-computed value.

        At pH 6.5: loam gives a 10% bonus, sandy_loam gives a 15% bonus.
        Weighted: (10 * 60 + 15 * 40) / 100 = 12.0
        """
        ph_level = 6.500
        soil_types = {"loam": 60.0, "sandy_loam": 40.0}

        result = YieldCalculator.weighted_ph_bonus_percent(ph_level, soil_types)

        assert result == 12.0

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_weighted_ph_bonus_percent_with_an_empty_distribution_applies_no_bonus(
        self, soil_types
    ):
        """
        Test that an empty or missing soil_types distribution applies no
        pH bonus.

        :param soil_types: (dict | None) the soil type distribution to test
        """
        result = YieldCalculator.weighted_ph_bonus_percent(6.500, soil_types)
        assert result == 0.0

    def test_weighted_ph_bonus_percent_ignores_unknown_soil_type_keys(self):
        """
        Test that unknown soil type keys are ignored, and the bonus is
        calculated only from the shares of the recognised soil types.
        """
        ph_level = 6.500
        expected = YieldCalculator.ph_level_to_percent(ph_level, SoilTypes.LOAM)

        result = YieldCalculator.weighted_ph_bonus_percent(
            ph_level, {"loam": 50.0, "not-a-real-soil-type": 50.0}
        )

        assert result == expected

    def test_estimate_harvest_income_subtracts_costs(self):
        """
        Test harvest income is the harvest value minus seed and
        fertilizer costs.
        """
        assert YieldCalculator.estimate_harvest_income(10000.0, 1500.25, 2499.75) == 6000.0


class _SimpleCrop:
    """A minimal stand-in for a Crop, for testing the weighted target helpers."""

    def __init__(self, yield_potential: dict[str, float] | None = None):
        self.yield_potential = yield_potential


class TestYieldCalculatorWeightedTargets:
    """Unit tests for the soil-weighted soil_yield_potential/target_ph helpers."""

    def test_soil_yield_potential_with_a_single_soil(self):
        """Test soil_yield_potential with a single, fully-weighted soil type."""
        crop = _SimpleCrop(yield_potential={"loam": 1.25})
        assert YieldCalculator.soil_yield_potential(crop, {"loam": 100.0}) == 1.25

    def test_soil_yield_potential_with_a_mixed_soil_split(self):
        """
        Test soil_yield_potential against a hand calculation:
        (1.25 * 60 + 1.0 * 40) / 100 = 1.15
        """
        crop = _SimpleCrop(yield_potential={"loam": 1.25, "sandy_loam": 1.0})
        result = YieldCalculator.soil_yield_potential(crop, {"loam": 60.0, "sandy_loam": 40.0})
        assert result == 1.15

    def test_soil_yield_potential_falls_back_when_soil_types_is_empty(self):
        """Test soil_yield_potential falls back to 1.0 with no soil data."""
        crop = _SimpleCrop(yield_potential={"loam": 1.25})
        assert YieldCalculator.soil_yield_potential(crop, {}) == 1.0
        assert YieldCalculator.soil_yield_potential(crop, None) == 1.0

    def test_soil_yield_potential_falls_back_when_crop_has_no_potentials(self):
        """Test soil_yield_potential falls back when the crop has no Precision Farming data."""
        crop = _SimpleCrop(yield_potential=None)
        assert YieldCalculator.soil_yield_potential(crop, {"loam": 100.0}) == 1.0

    def test_soil_yield_potential_ignores_unknown_soil_keys(self):
        """Test soil_yield_potential ignores soil type keys the crop has no potential for."""
        crop = _SimpleCrop(yield_potential={"loam": 1.25})
        result = YieldCalculator.soil_yield_potential(crop, {"loam": 50.0, "not-a-soil": 50.0})
        assert result == 1.25

    def test_target_ph_with_a_single_soil(self):
        """Test target_ph with a single, fully-weighted soil type."""
        assert YieldCalculator.target_ph({"loam": 100.0}) == 6.75

    def test_target_ph_with_a_mixed_soil_split(self):
        """
        Test target_ph against a hand calculation:
        (6.75 * 60 + 6.5 * 40) / 100 = 6.65
        """
        result = YieldCalculator.target_ph({"loam": 60.0, "sandy_loam": 40.0})
        assert result == 6.65

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_target_ph_falls_back_to_none_when_soil_types_is_empty(self, soil_types):
        """Test target_ph returns None with no soil data."""
        assert YieldCalculator.target_ph(soil_types) is None

    def test_target_ph_ignores_unknown_soil_keys(self):
        """Test target_ph ignores unrecognised soil type keys."""
        result = YieldCalculator.target_ph({"loam": 50.0, "not-a-real-soil-type": 50.0})
        assert result == 6.75
