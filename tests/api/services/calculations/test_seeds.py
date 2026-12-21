"""
Python module containing unit tests for the seed calculator.
"""

import pytest

from src.api.core.repositories import FarmlandRepository
from src.api.services.calculations.seeds import SeedCalculator


@pytest.mark.usefixtures("db", "unit_test_user")
class TestSeedCalculator:
    @pytest.mark.parametrize(
        "farmland_index, expected_level, expected_liters_per_ha",
        [
            (0, "high", 200.0),  # sandy loam: high has the best yield factor
            (1, "medium", 150.0),  # loam: medium and high tie, so the fewer litres level wins
        ],
    )
    def test_build_plan_chooses_the_best_yield_factor_level_breaking_ties_on_liters(
        self,
        precision_farming_farmlands,
        wheat,
        farmland_index,
        expected_level,
        expected_liters_per_ha,
    ) -> None:
        """
        Test that each zone uses the best seed rate level, fewest litres on a tie.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands fixture
        :param wheat: (Crop) Wheat, with Precision Farming seed rates
        :param farmland_index: (int) index of the farmland to sow
        :param expected_level: (str) the seed rate level expected to be chosen
        :param expected_liters_per_ha: (float) the chosen level's litres per hectare
        """
        farmland = precision_farming_farmlands[farmland_index]
        plan = SeedCalculator(wheat, farmland).build_plan()
        soil = next(iter(plan.choices))

        assert plan.choices[soil].level == expected_level
        assert plan.choices[soil].liters_per_ha == expected_liters_per_ha

    def test_flat_rate_when_the_crop_has_no_seed_rates(
        self, precision_farming_farmland, barley
    ) -> None:
        """
        Test that a crop with no seed rates uses its flat seed rate on a Precision Farming farm.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param barley: (Crop) Barley, with no seed rates
        """
        plan = SeedCalculator(barley, precision_farming_farmland).build_plan()

        assert plan.liters == 7500.0

    def test_flat_rate_on_a_base_game_farm_even_with_seed_rates(
        self, base_game_farmland, wheat
    ) -> None:
        """
        Test that a base game farm uses the flat seed rate.

        :param base_game_farmland: (Farmland) a 15 ha base game farmland
        :param wheat: (Crop) Wheat, with Precision Farming seed rates
        """
        plan = SeedCalculator(wheat, base_game_farmland).build_plan()

        assert plan.liters == 7500.0

    async def test_combining_an_equal_sized_farmland_doubles_the_flat_rate_litres(
        self, db, farm, base_game_farmland, wheat
    ) -> None:
        """
        Test that the seed litres double when an equal-sized farmland is combined in.

        :param db: (Session) database session fixture
        :param farm: (Farm) farm fixture
        :param base_game_farmland: (Farmland) base game farmland fixture
        :param wheat: (Crop) Wheat, with Precision Farming seed rates
        """
        farmland_repository = FarmlandRepository(db)
        baseline = SeedCalculator(wheat, base_game_farmland).build_plan()

        equal_sized_member = await farmland_repository.create(
            farm_id=farm.id, number=50, size_ha=base_game_farmland.size_ha, owned=True
        )
        await farmland_repository.update(equal_sized_member, combined_into_id=base_game_farmland.id)
        await db.refresh(base_game_farmland)

        combined = SeedCalculator(wheat, base_game_farmland).build_plan()

        assert combined.liters == baseline.liters * 2
