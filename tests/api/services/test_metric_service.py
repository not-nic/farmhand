"""
Metrics Service Unit Tests.
"""

import pytest

from src.api.constants import Difficulty, FertilizerTypes, FSData, SoilTypes
from src.api.core.repositories import CropRepository
from src.api.services.metrics import MetricService
from src.api.services.metrics.utils import (
    calculate_fertilizer_kg,
    calculate_fertilizer_usage_by_time,
)


@pytest.mark.asyncio
@pytest.mark.usefixtures("db", "unit_test_user", "mock_crop_data")
class TestMetricService:
    @pytest.fixture
    def valid_crop(self, db):
        """Fixture of a normal valid crop (Wheat)."""
        return CropRepository(db).get_by_id(1)

    @pytest.fixture
    def edge_case_crop(self, db):
        """Fixture of an edge case crop (one with 0 base yield / 0 nitrogen)."""
        return CropRepository(db).get_by_id(4)

    async def test_calculate_yield_on_base_game_farmland(self, db, base_game_farmland, valid_crop):
        """
        Test that yield can be calculated on a base game farmland and
        return the expected results by getting the yield_improvement_score
        from the farmland fixture.
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(base_game_farmland, valid_crop)

        # magic number for tests instead of calculating yield again
        yield_improvement_value = 17800.0
        expected_yield = float(base_game_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    async def test_calculate_yield_on_precision_farming_farmland(
        self, db, precision_farming_farmland, valid_crop
    ):
        """
        Test that yield can be calculated on a precision farming farmland and
        return the expected results by getting the yield_improvement_score
        from the farmland fixture.
        :param precision_farming_farmland: farmland fixture
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(precision_farming_farmland, valid_crop)

        # magic number for tests instead of calculating yield again
        yield_improvement_value = 17800.0
        expected_yield = float(precision_farming_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    async def test_calculate_yield_on_precision_farming_farmland_with_edge_case_crop(
        self, db, precision_farming_farmland, edge_case_crop
    ):
        """
        Test that yield can be calculated on a precision farming farmland and
        return 0 for edge case crops.
        :param precision_farming_farmland: farmland fixture
        :param edge_case_crop: edge case crop fixture
        """

        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(
            precision_farming_farmland, edge_case_crop
        )

        assert actual_yield == 0

    async def test_calculate_yield_on_precision_farming_farmland_with_excess_nitrogen(
        self, db, precision_farming_farmland, valid_crop
    ):
        """
        Test that yield can be calculated on a precision farming farmland and
        return the correct yield for excess nitrogen
        from the farmland fixture.
        :param precision_farming_farmland: farmland fixture
        :param valid_crop: valid crop fixture
        """
        precision_farming_farmland.precision_state.nitrogen_level = 250
        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(precision_farming_farmland, valid_crop)

        # magic number for tests instead of calculating yield again
        yield_improvement_value = 16999.0
        expected_yield = float(precision_farming_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    @pytest.mark.parametrize(
        "ph_level, expected_yield",
        [
            (9.0, 16465.0),
            (0.0, 16465.0),
        ],
    )
    async def test_calculate_yield_on_precision_farming_farmland_with_different_ph_levels(
        self, db, precision_farming_farmland, valid_crop, ph_level: float, expected_yield: float
    ):
        """
        Test that yield can be calculated on a precision farming farmland and
        return the correct yield for various pH levels (both excess and reduced).
        :param precision_farming_farmland: farmland fixture
        :param valid_crop: valid crop fixture
        :param ph_level: pH level to test with
        :param expected_yield: the expected yield for the given pH level
        """

        precision_farming_farmland.precision_state.ph_level = ph_level
        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(precision_farming_farmland, valid_crop)

        yield_improvement_value = 16465.0
        expected_yield_calculated = (
            float(precision_farming_farmland.size_ha) * yield_improvement_value
        )

        assert actual_yield == expected_yield_calculated

    @pytest.mark.parametrize(
        "difficulty, expected_multiplier",
        [
            (Difficulty.EASY, Difficulty.EASY.multiplier),
            (Difficulty.MEDIUM, Difficulty.MEDIUM.multiplier),
            (Difficulty.HARD, Difficulty.HARD.multiplier),
        ],
    )
    async def test_estimate_profit_with_difficulties(
        self, db, farm, base_game_farmland, valid_crop, difficulty, expected_multiplier
    ):
        """
        Test estimating the profit for a farmland with farm difficulty levels.
        :param farm: the farm object
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        :param difficulty: the difficulty level for the test
        :param expected_multiplier: the expected multiplier based on difficulty
        """

        farm.difficulty = difficulty

        metrics_service = MetricService(db)
        farmland_yield = await metrics_service.calculate_yield(base_game_farmland, valid_crop)
        actual_profit = await metrics_service.estimate_profit(
            base_game_farmland, farmland_yield, valid_crop
        )

        expected_profit = (farmland_yield * valid_crop.price) * expected_multiplier

        assert actual_profit == expected_profit

    async def test_calculate_seed_usage(self, db, base_game_farmland, valid_crop):
        """
        Test that when the seed usage is calculated for a farmland
        and its crop the correct value is returned.
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)

        result = await metrics_service.calculate_seed_usage(base_game_farmland, valid_crop)
        expected_seed_usage = valid_crop.seeds_per_ha * float(base_game_farmland.size_ha)

        assert result == expected_seed_usage

    async def test_calculate_seed_usage_for_a_different_crop(self, db, base_game_farmland):
        """
        Test that when the seed usage is calculated for a farmland
        and a different crop the correct result is returned.
        :param base_game_farmland: base game farmland fixture.
        """

        metrics_service = MetricService(db)
        crop_repository = CropRepository(db)

        other_crop = crop_repository.get_by_type("Maize")
        result = await metrics_service.calculate_seed_usage(base_game_farmland, other_crop)
        expected_seed_usage = other_crop.seeds_per_ha * float(base_game_farmland.size_ha)

        assert result == expected_seed_usage

    async def test_estimate_seed_costs(self, db, base_game_farmland, valid_crop):
        """
        test that the seed costs are correctly calculated.
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)
        usage = await metrics_service.calculate_seed_usage(base_game_farmland, valid_crop)

        result = metrics_service.estimate_seed_costs(usage)
        expected_result = usage * FSData.BASE_SEED_PRICE.value

        assert result == expected_result

    async def test_calculate_base_game_fertilizer_usage(self, db, base_game_farmland):
        """
        Test calculating the fertilizer usage on a base game farmland,
        by calculating the size of the fixture's farmland against the
        base 'SOLID' fertilizer type.
        :param base_game_farmland: base game farmland fixture.
        """

        metrics_service = MetricService(db)
        result = await metrics_service.calculate_fertilizer_usage(base_game_farmland)
        expected_result = calculate_fertilizer_usage_by_time(
            field_size=float(base_game_farmland.size_ha),
            fertilizer_type=FertilizerTypes.SOLID,
        )

        assert result == expected_result

    async def test_calculate_precision_farming_farmland_fertilizer_usage(
        self, db, precision_farming_farmland
    ):
        """
        Test calculating the fertilizer usage on a precision farming farmland,
        by calculating against the farmland's nitrogen level.
        :param precision_farming_farmland: the farmland fixture.
        """

        precision_farming_farmland.precision_state.nitrogen_level = 10

        metrics_service = MetricService(db)
        result = await metrics_service.calculate_fertilizer_usage(precision_farming_farmland)

        expected_result = (
            calculate_fertilizer_kg(
                rate=precision_farming_farmland.precision_state.nitrogen_level,
                field_size=float(precision_farming_farmland.size_ha),
            )
            / FSData.SOLID_FERTILIZER_DENSITY.value
        )

        assert result == expected_result

    async def test_calculate_fertilizer_cost(self, db, base_game_farmland):
        """
        Test that when calculating the cost to fertilize a farmland
        it matches the calculation of 'fertilizer' * BASE_FERTILIZER PRICE (1.92)
        :param base_game_farmland: base game farmland fixture.
        """

        metrics_service = MetricService(db)
        fertilizer = await metrics_service.calculate_fertilizer_usage(base_game_farmland)

        result = metrics_service.calculate_fertilizer_cost(
            fertilizer_usage=fertilizer, fertilizer_type=FertilizerTypes.SOLID
        )

        assert result == fertilizer * FSData.BASE_SOLID_FERTILIZER_PRICE.value

    async def test_fertilizer_usage_by_time_with_invalid_fertilizer_type(self, base_game_farmland):
        """
        Test calculating the fertilizer usage with an invalid fertilizer type.
        :param base_game_farmland: the farmland fixture.
        """

        with pytest.raises(ValueError, match="Invalid fertilizer type. Expected: "):
            calculate_fertilizer_usage_by_time(
                field_size=float(base_game_farmland.size_ha),
                fertilizer_type="invalid-type",
            )

    def test_weighted_ph_bonus_percent_with_a_single_soil_matches_ph_level_to_percent(self):
        """
        Test that a single soil type at 100% share gives the same result as
        calling ph_level_to_percent directly for that soil type.
        """
        ph_level = 6.500

        expected = MetricService.ph_level_to_percent(ph_level, SoilTypes.SANDY_LOAM)
        result = MetricService.weighted_ph_bonus_percent(ph_level, {"sandy_loam": 100.0})

        assert result == expected

    def test_weighted_ph_bonus_percent_with_a_mixed_soil_split(self):
        """
        Test that a mixed soil composition gives the weighted average of each
        soil type's pH bonus, checked against a hand-computed value.

        At pH 6.5: loam gives a 10% bonus, sandy_loam gives a 15% bonus.
        Weighted: (10 * 60 + 15 * 40) / 100 = 12.0
        """
        ph_level = 6.500
        soil_types = {"loam": 60.0, "sandy_loam": 40.0}

        result = MetricService.weighted_ph_bonus_percent(ph_level, soil_types)

        assert result == 12.0

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_weighted_ph_bonus_percent_with_an_empty_distribution_applies_no_bonus(
        self, soil_types
    ):
        """
        Test that an empty or missing soil_types distribution applies no pH bonus.
        """
        result = MetricService.weighted_ph_bonus_percent(6.500, soil_types)
        assert result == 0.0

    def test_weighted_ph_bonus_percent_ignores_unknown_soil_type_keys(self):
        """
        Test that unknown soil type keys are ignored, and the bonus is calculated
        only from the shares of the recognised soil types.
        """
        ph_level = 6.500
        expected = MetricService.ph_level_to_percent(ph_level, SoilTypes.LOAM)

        result = MetricService.weighted_ph_bonus_percent(
            ph_level, {"loam": 50.0, "not-a-real-soil-type": 50.0}
        )

        assert result == expected
