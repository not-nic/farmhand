"""
Python module containing unit tests for the yield calculator.
"""

import pytest

from src.api.constants import Difficulty, FertilizerTypes
from src.api.services.calculations.flags import FlagKind
from src.api.services.calculations.game_values import FERTILIZER_PRICE_PER_LITER
from src.api.services.calculations.yields import YieldCalculator, calculate_fertilizer_usage_by_time


@pytest.mark.usefixtures("db", "unit_test_user")
class TestYieldCalculator:
    def test_calculate_yield_on_base_game_farmland(self, base_game_farmland, wheat):
        """
        Test that yield can be calculated on a base game farmland and
        return the expected results, using a hand-computed yield
        improvement value instead of recalculating it.

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        """
        actual_yield = YieldCalculator.calculate_yield(base_game_farmland, wheat)

        yield_improvement_value = 17800.0
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_drops_by_the_plow_bonus_when_plow_is_outstanding(
        self, base_game_farmland, wheat
    ):
        """
        Test that the plow bonus (15%) isn't counted when the plow flag is
        outstanding, dropping the expected yield from 17800 to 16465 per
        ha (17800 - (8900 * 0.15)).

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        """
        actual_yield = YieldCalculator.calculate_yield(
            base_game_farmland, wheat, frozenset({FlagKind.PLOW})
        )

        yield_improvement_value = 16465.0
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_still_counts_the_mulch_bonus_when_everything_else_is_outstanding(
        self, base_game_farmland, wheat
    ):
        """
        Test that the mulch bonus (2.5%) always counts, even when the
        plow, roll and spray flags are all outstanding: 8900 base + 222.5
        mulch + 5340 base game fertilization (45% fertilized + 15% limed)
        = 14462.5 per ha. An organic farmland's weed flag drops the same
        bonus as spray.

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        """
        outstanding = frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.SPRAY})
        actual_yield = YieldCalculator.calculate_yield(base_game_farmland, wheat, outstanding)

        yield_improvement_value = 14462.5
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

        weed_outstanding = frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.WEED})
        weed_yield = YieldCalculator.calculate_yield(base_game_farmland, wheat, weed_outstanding)

        assert weed_yield == expected_yield

    def test_calculate_yield_on_precision_farming_farmland(self, precision_farming_farmland, wheat):
        """
        Test that yield can be calculated on a precision farming farmland,
        assuming the correct nitrogen/pH rate is always applied: the base
        increases (12460) are scaled by the soil's yield potential (1.0
        for 100% sandy_loam) and the full pH bonus for sandy_loam's own
        optimal pH (15%) is added: 12460 * 1.0 + 8900 * 0.15 = 13795.

        :param precision_farming_farmland: (Farmland) farmland fixture
        :param wheat: (Crop) wheat fixture
        """
        actual_yield = YieldCalculator.calculate_yield(precision_farming_farmland, wheat)

        yield_improvement_value = 13795.0
        expected_yield = float(precision_farming_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    def test_calculate_yield_on_precision_farming_farmland_with_edge_case_crop(
        self, precision_farming_farmland, oilseed_radish
    ):
        """
        Test that yield can be calculated on a precision farming farmland
        and return 0 for edge case crops.

        :param precision_farming_farmland: (Farmland) farmland fixture
        :param oilseed_radish: (Crop) edge case crop fixture
        """
        actual_yield = YieldCalculator.calculate_yield(precision_farming_farmland, oilseed_radish)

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
        self, farm, base_game_farmland, wheat, difficulty, expected_multiplier
    ):
        """
        Test estimating the harvest value for a farmland with farm
        difficulty levels.

        :param farm: (Farm) the farm object
        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        :param difficulty: (Difficulty) the difficulty level for the test
        :param expected_multiplier: (float) the expected multiplier based on difficulty
        """
        farm.difficulty = difficulty

        farmland_yield = YieldCalculator.calculate_yield(base_game_farmland, wheat)
        actual_value = YieldCalculator.estimate_harvest_value(
            base_game_farmland, farmland_yield, wheat
        )

        expected_value = (farmland_yield * wheat.price_per_liter) * expected_multiplier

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

    def test_estimate_harvest_income_subtracts_costs(self):
        """
        Test harvest income is the harvest value minus seed and
        fertilizer costs.
        """
        assert YieldCalculator.estimate_harvest_income(10000.0, 1500.25, 2499.75) == 6000.0

    @pytest.mark.parametrize(
        "soil_types, expected",
        [
            ({"loam": 100.0}, 1.25),
            ({"loam": 60.0, "sandy_loam": 40.0}, 1.15),
            ({"loam": 50.0, "not-a-real-soil-type": 50.0}, 1.25),
        ],
    )
    def test_soil_yield_potential_weights_by_soil_share(self, wheat, soil_types, expected):
        """
        Test that soil_yield_potential weights the crop's yield potential by
        each known soil type's share, ignoring unknown soil keys: (1.25 * 60
        + 1.0 * 40) / 100 = 1.15 for a 60/40 loam/sandy loam split.

        :param wheat: (Crop) Wheat, with a yield potential per soil type
        :param soil_types: (dict[str, float]) the farmland's soil type distribution
        :param expected: (float) the expected weighted yield potential
        """
        assert YieldCalculator.soil_yield_potential(wheat, soil_types) == pytest.approx(expected)

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_soil_yield_potential_falls_back_to_one_with_no_soil_data(self, wheat, soil_types):
        """
        Test that soil_yield_potential falls back to 1.0 with no soil data.

        :param wheat: (Crop) Wheat, with a yield potential per soil type
        :param soil_types: (dict | None) the soil type distribution to test
        """
        assert YieldCalculator.soil_yield_potential(wheat, soil_types) == 1.0

    def test_soil_yield_potential_falls_back_to_one_without_precision_farming_data(self, barley):
        """
        Test that soil_yield_potential falls back to 1.0 for a crop with no yield potential.

        :param barley: (Crop) Barley, with no yield potential
        """
        assert YieldCalculator.soil_yield_potential(barley, {"loam": 100.0}) == 1.0

    @pytest.mark.parametrize(
        "soil_types, expected",
        [
            ({"loam": 100.0}, 6.75),
            ({"loam": 60.0, "sandy_loam": 40.0}, 6.65),
            ({"loam": 50.0, "not-a-real-soil-type": 50.0}, 6.75),
        ],
    )
    def test_target_ph_weights_by_soil_share(self, soil_types, expected):
        """
        Test that target_ph weights each known soil type's optimal pH by its
        share, ignoring unknown soil keys: (6.75 * 60 + 6.5 * 40) / 100 =
        6.65 for a 60/40 loam/sandy loam split.

        :param soil_types: (dict[str, float]) the farmland's soil type distribution
        :param expected: (float) the expected weighted target pH
        """
        assert YieldCalculator.target_ph(soil_types) == pytest.approx(expected)

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_target_ph_is_none_with_no_soil_data(self, soil_types):
        """
        Test that target_ph returns None with no soil data.

        :param soil_types: (dict | None) the soil type distribution to test
        """
        assert YieldCalculator.target_ph(soil_types) is None

    @pytest.mark.parametrize(
        "soil_types, expected",
        [
            ({"sandy_loam": 100.0}, 15),
            ({"loam": 60.0, "sandy_loam": 40.0}, 12.0),
            ({"loam": 50.0, "not-a-real-soil-type": 50.0}, 10),
        ],
    )
    def test_weighted_ph_bonus_percent_weights_by_soil_share(self, soil_types, expected):
        """
        Test that weighted_ph_bonus_percent weights each known soil type's
        pH bonus by its share, ignoring unknown soil keys: at pH 6.5, (10 *
        60 + 15 * 40) / 100 = 12.0 for a 60/40 loam/sandy loam split.

        :param soil_types: (dict[str, float]) the farmland's soil type distribution
        :param expected: (float) the expected weighted pH bonus percentage
        """
        assert YieldCalculator.weighted_ph_bonus_percent(6.500, soil_types) == expected

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_weighted_ph_bonus_percent_with_an_empty_distribution_applies_no_bonus(
        self, soil_types
    ):
        """
        Test that an empty or missing soil_types distribution applies no
        pH bonus.

        :param soil_types: (dict | None) the soil type distribution to test
        """
        assert YieldCalculator.weighted_ph_bonus_percent(6.500, soil_types) == 0.0
