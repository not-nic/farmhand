"""
Python module containing unit tests for the nitrogen calculator.
"""

from uuid import uuid4

import pytest

from src.api.constants import NitrogenSource
from src.api.core.db.models import NitrogenPass
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.game_values import ORGANIC_DEFAULT_RATE
from src.api.services.calculations.nitrogen import NitrogenCalculator

SLURRY = NitrogenSource.SLURRY
MANURE = NitrogenSource.MANURE
DIGESTATE = NitrogenSource.DIGESTATE
LIQUID = NitrogenSource.LIQUID_FERTILIZER


@pytest.mark.usefixtures("db", "unit_test_user")
class TestNitrogenCalculator:
    def test_target_sums_each_soils_hectares_by_its_rate(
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
        Test that a crop with no nitrogen targets needs no nitrogen: a 0 kg target and no passes.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param barley: (Crop) Barley, with no nitrogen targets
        """
        plan = NitrogenCalculator(barley, precision_farming_farmland).build_plan(
            False, False, [NitrogenPass(pass_number=1, source=LIQUID)], {}
        )

        assert plan.target_kg == 0
        assert plan.passes == []

    def test_credits_reduce_the_amount_to_apply(self, precision_farming_farmland, wheat) -> None:
        """
        Test that chopped straw and cover crop credits reduce the nitrogen needed.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            True, True, [NitrogenPass(pass_number=1, source=LIQUID)], {}
        )

        assert plan.passes[0].total_kg == 15.0 * (180 - 50.0)

    @pytest.mark.parametrize(
        "planned, expected_kg_per_ha",
        [
            ([(MANURE, None), (LIQUID, None)], [ORGANIC_DEFAULT_RATE.sandy_loam, 120]),
            ([(DIGESTATE, 20), (SLURRY, 20), (MANURE, 20), (LIQUID, None)], [20, 20, 20, 120]),
            ([(SLURRY, 50), (MANURE, 50)], [50, 50]),
            ([(SLURRY, 300), (MANURE, 50)], [180, 0]),
        ],
        ids=["default organic rate", "several passes then finish", "stops short", "capped"],
    )
    def test_each_pass_spreads_its_rate_up_to_what_is_still_needed(
        self, precision_farming_farmland, wheat, planned, expected_kg_per_ha
    ) -> None:
        """
        Test that each pass spreads its rate, the default organic rate or the rest, never over the 180 kg/ha target.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with a 180 kg/ha target on sandy loam
        :param planned: (list[tuple[NitrogenSource, int | None]]) each pass's source and rate
        :param expected_kg_per_ha: (list[float]) the kg/ha each pass should spread
        """
        passes = [
            NitrogenPass(pass_number=number, source=source, kg_per_ha=rate)
            for number, (source, rate) in enumerate(planned, start=1)
        ]

        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            False, False, passes, {}
        )

        assert [item.kg_per_ha for item in plan.passes] == pytest.approx(expected_kg_per_ha)

    def test_a_spread_pass_keeps_its_recorded_amount_when_the_plan_changes(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test that a spread pass keeps the amount recorded for it and counts as in place, and the rest still finishes the target.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with a 180 kg/ha target on sandy loam
        """
        spread_pass = NitrogenPass(id=uuid4(), pass_number=1, source=MANURE, kg_per_ha=100)
        passes = [spread_pass, NitrogenPass(pass_number=2, source=LIQUID)]

        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            False, False, passes, {spread_pass.id: SoilTypeValues(sandy_loam=30)}
        )

        assert [item.kg_per_ha for item in plan.passes] == [30, 150]
        assert plan.in_place_kg_per_ha == 30

    @pytest.mark.parametrize(
        "source, expected_liters",
        [
            (SLURRY, 750000),
            (DIGESTATE, 545454.5),
            (MANURE, 551020.4),
            (LIQUID, 6923.1),
            (NitrogenSource.SOLID_FERTILIZER, 12500),
        ],
    )
    def test_pass_liters_use_the_sources_nitrogen_by_weight(
        self, precision_farming_farmland, wheat, source: NitrogenSource, expected_liters: float
    ) -> None:
        """
        Test that a pass's liters are its nitrogen divided by the source's nitrogen per kg times its kg per litre.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        :param source: (NitrogenSource) nitrogen source of the single pass
        :param expected_liters: (float) litres needed to supply the whole 2700 kg target
        """
        plan = NitrogenCalculator(wheat, precision_farming_farmland).build_plan(
            False, False, [NitrogenPass(pass_number=1, source=source)], {}
        )

        assert plan.passes[0].liters == pytest.approx(expected_liters, rel=1e-5)

    @pytest.mark.parametrize("entered, expected_rest", [(140, 0), (100, 40)])
    def test_the_rest_is_what_the_main_soil_has_left_on_mixed_soil(
        self, mixed_soil_farmland, wheat, entered, expected_rest
    ) -> None:
        """
        Test that the finishing pass spreads the main soil type's target minus the entered rate.

        :param mixed_soil_farmland: (Farmland) a farmland that's mostly loamy sand
        :param wheat: (Crop) Wheat, with a 140 kg/ha target on loamy sand
        :param entered: (int) the first pass's rate
        :param expected_rest: (int) the kg/ha left for the finishing pass
        """
        passes = [
            NitrogenPass(pass_number=1, source=SLURRY, kg_per_ha=entered),
            NitrogenPass(pass_number=2, source=LIQUID),
        ]

        plan = NitrogenCalculator(wheat, mixed_soil_farmland).build_plan(False, False, passes, {})

        assert plan.passes[1].kg_per_ha == pytest.approx(expected_rest)
