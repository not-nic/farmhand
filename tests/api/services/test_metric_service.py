"""
Metrics Service Unit Tests.
"""

import pytest

from src.api.constants import Difficulty, FertilizerTypes, FSData, SoilTypes
from src.api.core.repositories import FarmlandRepository
from src.api.services.metrics import MetricService
from src.api.services.metrics.utils import (
    calculate_fertilizer_kg,
    calculate_fertilizer_usage_by_time,
)


@pytest.mark.asyncio
@pytest.mark.usefixtures("db", "unit_test_user")
class TestMetricService:
    @pytest.fixture
    def valid_crop(self, farm_crops):
        """Fixture of a normal valid crop (Wheat)."""
        return next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

    @pytest.fixture
    def edge_case_crop(self, farm_crops):
        """Fixture of an edge case crop (one with 0 base yield / 0 nitrogen)."""
        return next(crop for crop in farm_crops if crop.fruit_type == "OILSEED_RADISH")

    @pytest.fixture
    def farmland_repository(self, db):
        """Farmland Repository Instance fixture."""
        return FarmlandRepository(db)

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
        Test that yield can be calculated on a precision farming farmland,
        assuming the correct nitrogen/pH rate is always applied: the base
        increases (12460) are scaled by the soil's yield potential (1.0 for
        100% sandy_loam) and the full pH bonus for sandy_loam's own optimal
        pH (15%) is added: 12460 * 1.0 + 8900 * 0.15 = 13795.
        :param precision_farming_farmland: farmland fixture
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)
        actual_yield = await metrics_service.calculate_yield(precision_farming_farmland, valid_crop)

        yield_improvement_value = 13795.0
        expected_yield = float(precision_farming_farmland.size_ha) * yield_improvement_value

        assert actual_yield == expected_yield

    async def test_calculate_yield_on_precision_farming_farmland_ignores_actual_readings(
        self, db, precision_farming_farmland, valid_crop
    ):
        """
        Test that a precision farming farmland's actual nitrogen_level/ph_level
        readings no longer drive the yield estimate: the correct rate is
        always assumed to be applied.
        :param precision_farming_farmland: farmland fixture
        :param valid_crop: valid crop fixture.
        """
        metrics_service = MetricService(db)
        baseline_yield = await metrics_service.calculate_yield(
            precision_farming_farmland, valid_crop
        )

        precision_farming_farmland.precision_state.nitrogen_level = 9999
        precision_farming_farmland.precision_state.ph_level = 0.1

        actual_yield = await metrics_service.calculate_yield(precision_farming_farmland, valid_crop)

        assert actual_yield == baseline_yield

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

    @pytest.mark.parametrize(
        "difficulty, expected_multiplier",
        [
            (Difficulty.EASY, Difficulty.EASY.multiplier),
            (Difficulty.MEDIUM, Difficulty.MEDIUM.multiplier),
            (Difficulty.HARD, Difficulty.HARD.multiplier),
        ],
    )
    async def test_estimate_harvest_value_with_difficulties(
        self, db, farm, base_game_farmland, valid_crop, difficulty, expected_multiplier
    ):
        """
        Test estimating the harvest value for a farmland with farm difficulty levels.
        :param farm: the farm object
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        :param difficulty: the difficulty level for the test
        :param expected_multiplier: the expected multiplier based on difficulty
        """

        farm.difficulty = difficulty

        metrics_service = MetricService(db)
        farmland_yield = await metrics_service.calculate_yield(base_game_farmland, valid_crop)
        actual_value = await metrics_service.estimate_harvest_value(
            base_game_farmland, farmland_yield, valid_crop
        )

        expected_value = (farmland_yield * valid_crop.price_per_liter) * expected_multiplier

        assert actual_value == expected_value

    async def test_calculate_seed_usage(self, db, base_game_farmland, valid_crop):
        """
        Test that when the seed usage is calculated for a farmland
        and its crop the correct value is returned.
        :param base_game_farmland: base game farmland fixture.
        :param valid_crop: valid crop fixture.
        """

        metrics_service = MetricService(db)

        result = await metrics_service.calculate_seed_usage(base_game_farmland, valid_crop)
        expected_seed_usage = valid_crop.seed_liters_per_ha * float(base_game_farmland.size_ha)

        assert result == expected_seed_usage

    async def test_calculate_seed_usage_for_a_different_crop(
        self, db, base_game_farmland, farm_crops
    ):
        """
        Test that when the seed usage is calculated for a farmland
        and a different crop the correct result is returned.
        :param base_game_farmland: base game farmland fixture.
        :param farm_crops: farm crops fixture.
        """

        metrics_service = MetricService(db)

        other_crop = next(crop for crop in farm_crops if crop.fruit_type == "MAIZE")
        result = await metrics_service.calculate_seed_usage(base_game_farmland, other_crop)
        expected_seed_usage = other_crop.seed_liters_per_ha * float(base_game_farmland.size_ha)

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

    async def test_calculate_base_game_fertilizer_usage(self, db, base_game_farmland, valid_crop):
        """
        Test calculating the fertilizer usage on a base game farmland,
        by calculating the size of the fixture's farmland against the
        base 'SOLID' fertilizer type.
        :param base_game_farmland: base game farmland fixture.
        """

        metrics_service = MetricService(db)
        result = await metrics_service.calculate_fertilizer_usage(base_game_farmland, valid_crop)
        expected_result = calculate_fertilizer_usage_by_time(
            field_size=float(base_game_farmland.size_ha),
            fertilizer_type=FertilizerTypes.SOLID,
        )

        assert result == expected_result

    async def test_calculate_precision_farming_farmland_fertilizer_usage(
        self, db, precision_farming_farmland, valid_crop
    ):
        """
        Test calculating the fertilizer usage on a precision farming farmland,
        by calculating against the crop's soil-weighted target nitrogen (180
        kg/ha for 100% sandy_loam), ignoring the farmland's actual nitrogen_level.
        :param precision_farming_farmland: the farmland fixture.
        """

        precision_farming_farmland.precision_state.nitrogen_level = 10

        metrics_service = MetricService(db)
        result = await metrics_service.calculate_fertilizer_usage(
            precision_farming_farmland, valid_crop
        )

        target_nitrogen_kg_ha = MetricService.target_nitrogen(
            valid_crop, precision_farming_farmland.soil_types
        )
        expected_result = (
            calculate_fertilizer_kg(
                rate=target_nitrogen_kg_ha,
                field_size=float(precision_farming_farmland.size_ha),
            )
            / FSData.SOLID_FERTILIZER_DENSITY.value
        )

        assert target_nitrogen_kg_ha == 180.0
        assert result == expected_result

    async def test_calculate_fertilizer_cost(self, db, base_game_farmland, valid_crop):
        """
        Test that when calculating the cost to fertilize a farmland
        it matches the calculation of 'fertilizer' * BASE_FERTILIZER PRICE (1.92)
        :param base_game_farmland: base game farmland fixture.
        """

        metrics_service = MetricService(db)
        fertilizer = await metrics_service.calculate_fertilizer_usage(
            base_game_farmland, valid_crop
        )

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

    async def test_build_estimates_for_precision_farming_includes_targets(
        self, db, precision_farming_farmland, valid_crop
    ):
        """
        Test that a precision farming farmland's estimates include the
        soil-weighted target nitrogen and pH, and a yield using the soil's
        yield potential.
        """
        metrics_service = MetricService(db)
        estimates = await metrics_service.build_estimates(precision_farming_farmland, valid_crop)

        assert estimates.target_nitrogen_kg_ha == 180.0
        assert estimates.target_ph == 6.5
        assert estimates.estimated_yield.potential_yield == (
            float(precision_farming_farmland.size_ha) * 13795.0
        )

    async def test_build_estimates_for_base_game_has_no_targets(
        self, db, base_game_farmland, valid_crop
    ):
        """
        Test that a base game farmland's estimates have no target nitrogen/pH,
        and its yield calculation is unaffected by the Precision Farming changes.
        """
        metrics_service = MetricService(db)
        estimates = await metrics_service.build_estimates(base_game_farmland, valid_crop)

        assert estimates.target_nitrogen_kg_ha is None
        assert estimates.target_ph is None
        assert estimates.estimated_yield.potential_yield == (
            float(base_game_farmland.size_ha) * 17800.0
        )

    def test_estimate_harvest_income_subtracts_costs(self):
        """
        Test harvest income is the harvest value minus seed and fertilizer costs.
        """
        assert MetricService.estimate_harvest_income(10000.0, 1500.25, 2499.75) == 6000.0

    async def test_build_estimates_includes_harvest_income(
        self, db, base_game_farmland, valid_crop
    ):
        """
        Test the estimates' harvest income matches the harvest value less seed and fertilizer costs.
        """
        estimates = await MetricService(db).build_estimates(base_game_farmland, valid_crop)

        assert estimates.estimated_harvest_income == round(
            estimates.estimated_yield.harvest_value
            - estimates.estimated_seed_usage.seed_costs
            - estimates.estimated_fertilizer_usage.fertilizer_costs,
            3,
        )

    async def test_calculate_seed_usage_doubles_when_an_equal_sized_farmland_is_combined_in(
        self, db, farm, base_game_farmland, valid_crop, farmland_repository
    ):
        """
        Test that combining an equal-sized farmland into a main farmland
        doubles the seed usage estimate, since 'field_size_ha' is used
        instead of the main farmland's own 'size_ha'.
        """
        baseline_usage = await MetricService(db).calculate_seed_usage(
            base_game_farmland, valid_crop
        )

        equal_sized_member = farmland_repository.create(
            farm_id=farm.id,
            number=50,
            size_ha=base_game_farmland.size_ha,
            owned=True,
        )
        farmland_repository.update(equal_sized_member, combined_into_id=base_game_farmland.id)
        db.refresh(base_game_farmland)

        combined_usage = await MetricService(db).calculate_seed_usage(
            base_game_farmland, valid_crop
        )

        assert combined_usage == pytest.approx(baseline_usage * 2)


class SimpleCrop:
    """A minimal stand-in for a Crop, for testing the weighted target helpers."""

    def __init__(
        self,
        nitrogen_targets: dict[str, float] | None = None,
        yield_potential: dict[str, float] | None = None,
        nitrogen_per_kg_ha: int | None = None,
    ):
        self.nitrogen_targets = nitrogen_targets
        self.yield_potential = yield_potential
        self.nitrogen_per_kg_ha = nitrogen_per_kg_ha


class TestMetricServiceWeightedTargets:
    """Unit tests for the soil-weighted target_nitrogen/target_ph/soil_yield_potential helpers."""

    def test_target_nitrogen_with_a_single_soil(self):
        """Test target_nitrogen with a single, fully-weighted soil type."""
        crop = SimpleCrop(nitrogen_targets={"loam": 200.0}, nitrogen_per_kg_ha=150)
        assert MetricService.target_nitrogen(crop, {"loam": 100.0}) == 200.0

    def test_target_nitrogen_with_a_mixed_soil_split(self):
        """
        Test target_nitrogen against a hand calculation:
        (200 * 60 + 180 * 40) / 100 = 192.0
        """
        crop = SimpleCrop(nitrogen_targets={"loam": 200.0, "sandy_loam": 180.0})
        result = MetricService.target_nitrogen(crop, {"loam": 60.0, "sandy_loam": 40.0})
        assert result == 192.0

    def test_target_nitrogen_falls_back_when_soil_types_is_empty(self):
        """Test target_nitrogen falls back to 'nitrogen_per_kg_ha' with no soil data."""
        crop = SimpleCrop(nitrogen_targets={"loam": 200.0}, nitrogen_per_kg_ha=150)
        assert MetricService.target_nitrogen(crop, {}) == 150
        assert MetricService.target_nitrogen(crop, None) == 150

    def test_target_nitrogen_falls_back_when_crop_has_no_targets(self):
        """Test target_nitrogen falls back when the crop has no Precision Farming data."""
        crop = SimpleCrop(nitrogen_targets=None, nitrogen_per_kg_ha=150)
        assert MetricService.target_nitrogen(crop, {"loam": 100.0}) == 150

    def test_target_nitrogen_ignores_unknown_soil_keys(self):
        """Test target_nitrogen ignores soil type keys the crop has no target for."""
        crop = SimpleCrop(nitrogen_targets={"loam": 200.0})
        result = MetricService.target_nitrogen(crop, {"loam": 50.0, "not-a-soil": 50.0})
        assert result == 200.0

    def test_soil_yield_potential_with_a_single_soil(self):
        """Test soil_yield_potential with a single, fully-weighted soil type."""
        crop = SimpleCrop(yield_potential={"loam": 1.25})
        assert MetricService.soil_yield_potential(crop, {"loam": 100.0}) == 1.25

    def test_soil_yield_potential_with_a_mixed_soil_split(self):
        """
        Test soil_yield_potential against a hand calculation:
        (1.25 * 60 + 1.0 * 40) / 100 = 1.15
        """
        crop = SimpleCrop(yield_potential={"loam": 1.25, "sandy_loam": 1.0})
        result = MetricService.soil_yield_potential(crop, {"loam": 60.0, "sandy_loam": 40.0})
        assert result == 1.15

    def test_soil_yield_potential_falls_back_when_soil_types_is_empty(self):
        """Test soil_yield_potential falls back to 1.0 with no soil data."""
        crop = SimpleCrop(yield_potential={"loam": 1.25})
        assert MetricService.soil_yield_potential(crop, {}) == 1.0
        assert MetricService.soil_yield_potential(crop, None) == 1.0

    def test_soil_yield_potential_falls_back_when_crop_has_no_potentials(self):
        """Test soil_yield_potential falls back when the crop has no Precision Farming data."""
        crop = SimpleCrop(yield_potential=None)
        assert MetricService.soil_yield_potential(crop, {"loam": 100.0}) == 1.0

    def test_soil_yield_potential_ignores_unknown_soil_keys(self):
        """Test soil_yield_potential ignores soil type keys the crop has no potential for."""
        crop = SimpleCrop(yield_potential={"loam": 1.25})
        result = MetricService.soil_yield_potential(crop, {"loam": 50.0, "not-a-soil": 50.0})
        assert result == 1.25

    def test_target_ph_with_a_single_soil(self):
        """Test target_ph with a single, fully-weighted soil type."""
        assert MetricService.target_ph({"loam": 100.0}) == 6.75

    def test_target_ph_with_a_mixed_soil_split(self):
        """
        Test target_ph against a hand calculation:
        (6.75 * 60 + 6.5 * 40) / 100 = 6.65
        """
        result = MetricService.target_ph({"loam": 60.0, "sandy_loam": 40.0})
        assert result == 6.65

    @pytest.mark.parametrize("soil_types", [{}, None])
    def test_target_ph_falls_back_to_none_when_soil_types_is_empty(self, soil_types):
        """Test target_ph returns None with no soil data."""
        assert MetricService.target_ph(soil_types) is None

    def test_target_ph_ignores_unknown_soil_keys(self):
        """Test target_ph ignores unrecognised soil type keys."""
        result = MetricService.target_ph({"loam": 50.0, "not-a-real-soil-type": 50.0})
        assert result == 6.75
