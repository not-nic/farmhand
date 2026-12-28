"""
Python module containing unit tests for the yield calculator.
"""

import pytest

from src.api.constants import Difficulty, FlagKind
from src.api.core.repositories import FarmlandRepository
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.yields import YieldCalculator


@pytest.mark.usefixtures("db", "unit_test_user")
class TestYieldCalculator:
    @pytest.mark.parametrize(
        "outstanding, per_ha",
        [
            (frozenset(), 17800.0),
            (frozenset({FlagKind.PLOW}), 16465.0),
            (frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.SPRAY}), 14462.5),
            (frozenset({FlagKind.PLOW, FlagKind.ROLL, FlagKind.WEED}), 14462.5),
        ],
    )
    def test_calculate_yield_on_base_game_farmland_drops_the_bonus_of_outstanding_flags(
        self, base_game_farmland, wheat, outstanding, per_ha
    ):
        """
        Test that the plow, roll and spray or weed bonuses are dropped when their flags are outstanding.

        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        :param outstanding: (frozenset[FlagKind]) flags still to do
        :param per_ha: (float) the expected yield per hectare
        """
        actual_yield = YieldCalculator(wheat, base_game_farmland).calculate_yield(outstanding)

        assert actual_yield == float(base_game_farmland.size_ha) * per_ha

    @pytest.mark.parametrize(
        "farmland_index, seed_yield_factors, per_ha",
        [
            (0, None, 13795.0),
            (1, None, 16910.0),
            (1, SoilTypeValues(loamy_sand=0.5), 16910.0),
            (1, SoilTypeValues(loam=0.5), 9122.5),
        ],
    )
    def test_calculate_yield_on_precision_farming_farmland_scales_by_soil_and_seed_factor(
        self, precision_farming_farmlands, wheat, farmland_index, seed_yield_factors, per_ha
    ):
        """
        Test that the yield is scaled by the soil's yield potential and seed yield factor, counting a missing factor as 1.0.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands fixture
        :param wheat: (Crop) wheat fixture
        :param farmland_index: (int) index of the farmland to calculate for
        :param seed_yield_factors: (SoilTypeValues | None) the seed plan's yield factor per soil type
        :param per_ha: (float) the expected yield per hectare
        """
        farmland = precision_farming_farmlands[farmland_index]

        actual_yield = YieldCalculator(wheat, farmland).calculate_yield(
            seed_yield_factors=seed_yield_factors
        )

        assert actual_yield == float(farmland.size_ha) * per_ha

    def test_calculate_yield_with_no_yield_potential_does_not_scale_by_soil(
        self, precision_farming_farmland, barley
    ):
        """
        Test that the yield multiplier is 1.0 for a crop with no yield potential.

        :param precision_farming_farmland: (Farmland) precision farming farmland fixture
        :param barley: (Crop) barley, with no yield potential
        """
        actual_yield = YieldCalculator(barley, precision_farming_farmland).calculate_yield()

        expected_per_ha = barley.yield_per_ha * 1.55
        assert actual_yield == pytest.approx(
            float(precision_farming_farmland.size_ha) * expected_per_ha
        )

    def test_calculate_yield_returns_zero_for_a_crop_with_no_base_yield(
        self, precision_farming_farmland, oilseed_radish
    ):
        """
        Test that the yield is 0 for a crop with no base yield.

        :param precision_farming_farmland: (Farmland) precision farming farmland fixture
        :param oilseed_radish: (Crop) oilseed radish fixture
        """
        calculator = YieldCalculator(oilseed_radish, precision_farming_farmland)

        assert calculator.calculate_yield() == 0

    @pytest.mark.parametrize("difficulty", list(Difficulty))
    def test_estimate_harvest_value_uses_the_farm_difficulty(
        self, farm, base_game_farmland, wheat, difficulty
    ):
        """
        Test that the harvest value is the yield times the crop's price and the farm's difficulty multiplier.

        :param farm: (Farm) the farm object
        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) wheat fixture
        :param difficulty: (Difficulty) the difficulty level for the test
        """
        farm.difficulty = difficulty
        calculator = YieldCalculator(wheat, base_game_farmland)
        farmland_yield = calculator.calculate_yield()

        expected_value = (farmland_yield * wheat.price_per_liter) * difficulty.multiplier

        assert calculator.estimate_harvest_value(farmland_yield) == expected_value

    def test_estimate_harvest_income_subtracts_costs(self):
        """
        Test that the harvest income is the harvest value minus seed and fertilizer costs.
        """
        assert YieldCalculator.estimate_harvest_income(10000.0, 1500.25, 2499.75) == 6000.0

    def test_target_ph_is_the_ideal_ph_of_the_farmland_soil(
        self, precision_farming_farmland, wheat
    ):
        """
        Test that the target pH is the ideal pH of the farmland's soil type.

        :param precision_farming_farmland: (Farmland) a farmland with 100% sandy loam soil
        :param wheat: (Crop) wheat fixture
        """
        assert YieldCalculator(wheat, precision_farming_farmland).target_ph == 6.5

    async def test_target_ph_is_none_with_no_soil_data(self, precision_farming_farmland, wheat, db):
        """
        Test that the target pH is None when the farmland has no soil data.

        :param precision_farming_farmland: (Farmland) precision farming farmland fixture
        :param wheat: (Crop) wheat fixture
        :param db: (AsyncSession) database session fixture
        """
        farmland = await FarmlandRepository(db).update(precision_farming_farmland, soil_types=None)

        assert YieldCalculator(wheat, farmland).target_ph is None
