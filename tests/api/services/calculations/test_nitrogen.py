"""
Python module containing unit tests for the nitrogen calculator.
"""

import pytest

from src.api.services.calculations.game_values import ORGANIC_DEFAULT_RATE, NitrogenSource
from src.api.services.calculations.nitrogen import NitrogenCalculator, NitrogenLayerSpec


@pytest.mark.usefixtures("db", "unit_test_user")
class TestNitrogenCalculator:
    def test_target_sums_each_zones_hectares_by_its_rate(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test that the nitrogen target is the farmland's hectares times the crop's target.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        target = NitrogenCalculator(wheat, precision_farming_farmland).target()

        assert target.kg == 2700.0

    def test_build_plan_with_no_nitrogen_targets_needs_no_nitrogen(
        self, precision_farming_farmland, barley
    ) -> None:
        """
        Test that a crop with no nitrogen targets needs no nitrogen: a 0 kg target and no layers.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param barley: (Crop) Barley, with no nitrogen targets
        """
        plan = NitrogenCalculator(barley, precision_farming_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
        )

        assert plan.target_kg == 0
        assert plan.layers == []

    def test_credits_reduce_the_amount_to_apply(self, precision_farming_farmland, wheat) -> None:
        """
        Test that chopped straw and cover crop credits reduce the nitrogen needed.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            chopped_straw=True,
            cover_crop=True,
            passes=[NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
        )

        assert plan.layers[0].total_kg == 15.0 * (180 - 50.0)

    def test_default_organic_layer_uses_the_default_rate(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test that the default organic layer uses the source's default rate.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )

        assert plan.layers[0].total_kg == 15.0 * ORGANIC_DEFAULT_RATE.sandy_loam

    def test_top_up_layer_fills_what_the_organic_layer_leaves(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test that the top-up layer's total is the target minus the default organic layer's total.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )

        assert plan.layers[1].total_kg == 1800.0

    @pytest.mark.parametrize(
        "source, expected_liters",
        [
            (NitrogenSource.SLURRY, 750000),
            (NitrogenSource.DIGESTATE, 545454.5),
            (NitrogenSource.MANURE, 551020.4),
            (NitrogenSource.LIQUID_FERTILIZER, 6923.1),
            (NitrogenSource.SOLID_FERTILIZER, 12500),
        ],
    )
    def test_layer_liters_use_the_sources_nitrogen_by_weight(
        self, precision_farming_farmland, wheat, source: NitrogenSource, expected_liters: float
    ) -> None:
        """
        Test that a layer's liters are its nitrogen divided by the source's nitrogen per kg times its kg per litre.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        :param source: (NitrogenSource) nitrogen source of the single layer
        :param expected_liters: (float) litres needed to supply the whole 2700 kg target
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[NitrogenLayerSpec(source=source)],
        )

        assert plan.layers[0].liters == pytest.approx(expected_liters, rel=1e-5)

    def test_applied_layers_count_toward_in_place(self, precision_farming_farmland, wheat) -> None:
        """
        Test that an applied layer counts as in place.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE, applied=True),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )

        assert plan.in_place_kg_per_ha == ORGANIC_DEFAULT_RATE.sandy_loam

    def test_organic_average_for_top_up_edit_derives_the_remaining_average(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test that editing the top-up gives the organic average left over.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        calculator = NitrogenCalculator(wheat, precision_farming_farmland)

        implied = calculator.organic_average_for_top_up_edit(
            target_average_kg_per_ha=180, credits_per_ha=0, new_top_up_average=30
        )

        assert implied == 150

    @pytest.mark.parametrize("entered, expected_top_up", [(140, 0), (100, 40)])
    def test_top_up_is_what_the_main_soil_has_left_on_mixed_soil(
        self, mixed_soil_farmland, wheat, entered, expected_top_up
    ) -> None:
        """
        Test that the top-up is the main soil type's target minus the entered organic amount.

        :param mixed_soil_farmland: (Farmland) a farmland that's mostly loamy sand
        :param wheat: (Crop) Wheat, with a 140 kg/ha target on loamy sand
        :param entered: (int) the organic amount entered
        :param expected_top_up: (int) the top-up amount left to spread
        """
        plan = NitrogenCalculator(wheat, mixed_soil_farmland).build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.SLURRY, average_kg_per_ha=entered),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )

        assert plan.layers[1].kg_per_ha == pytest.approx(expected_top_up)
