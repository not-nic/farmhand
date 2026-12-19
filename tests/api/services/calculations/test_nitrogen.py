"""
Nitrogen calculator unit tests, using the worked examples from
Calculations.md and the Seasons Planning Table Update doc.
"""

from dataclasses import dataclass

import pytest

from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.game_values import LayerRole, NitrogenSource
from src.api.services.calculations.nitrogen import (
    NitrogenCalculator,
    NitrogenCredits,
    NitrogenLayerSpec,
    PlannedLayer,
)
from src.api.services.calculations.soil_zones import RateRange

TOLERANCE = 0.005


@dataclass
class _Crop:
    """A minimal stand-in for a Crop, carrying only nitrogen_targets."""

    nitrogen_targets: dict[str, float] | None


class _Farmland:
    """A minimal stand-in for a Farmland, carrying only its soil split."""

    def __init__(self, field_soil_types: dict[str, float] | None, field_size_ha: float) -> None:
        self.field_soil_types = field_soil_types
        self.field_size_ha = field_size_ha


def _spelt_53() -> NitrogenCalculator:
    field_ha = 4.44
    soil_types = {
        "loamy_sand": 2.73 / field_ha * 100,
        "sandy_loam": 0.04 / field_ha * 100,
        "loam": 1.67 / field_ha * 100,
    }
    crop = _Crop(nitrogen_targets={"loamy_sand": 80, "sandy_loam": 100, "loam": 140})
    return NitrogenCalculator(crop, _Farmland(soil_types, field_ha))


def _triticale_70() -> NitrogenCalculator:
    field_ha = 3.19
    soil_types = {
        "loamy_sand": 1.30 / field_ha * 100,
        "sandy_loam": 1.63 / field_ha * 100,
        "loam": 0.26 / field_ha * 100,
    }
    crop = _Crop(nitrogen_targets={"loamy_sand": 150, "sandy_loam": 170, "loam": 190})
    return NitrogenCalculator(crop, _Farmland(soil_types, field_ha))


def _wheat_189() -> NitrogenCalculator:
    field_ha = 23.22
    soil_types = {
        "sandy_loam": 8.73 / field_ha * 100,
        "loam": 13.55 / field_ha * 100,
        "silty_clay": 0.94 / field_ha * 100,
    }
    crop = _Crop(nitrogen_targets={"sandy_loam": 180, "loam": 200, "silty_clay": 160})
    return NitrogenCalculator(crop, _Farmland(soil_types, field_ha))


class TestNitrogenTarget:
    def test_target_for_spelt_53(self) -> None:
        """
        Test that farmland #53's nitrogen target matches the spec's
        worked figure of 456 kg, shown as an 80-140 kg/ha range.
        """
        target = _spelt_53().target()

        assert target.kg == pytest.approx(456, rel=TOLERANCE)
        assert target.range == RateRange(min=80, max=140)

    def test_target_for_triticale_70(self) -> None:
        """
        Test that farmland #70's nitrogen target matches the spec's
        worked figure of 522 kg, shown as a 150-190 kg/ha range.
        """
        target = _triticale_70().target()

        assert target.kg == pytest.approx(522, rel=TOLERANCE)
        assert target.range == RateRange(min=150, max=190)

    def test_target_for_wheat_189_excludes_minor_silty_clay_zone_from_range(self) -> None:
        """
        Test that farmland #189's nitrogen target matches the spec's
        worked figure of 4,432 kg, with its silty clay zone (under 5%
        share) left out of the displayed range.
        """
        target = _wheat_189().target()

        assert target.kg == pytest.approx(4432, rel=TOLERANCE)
        assert target.range == RateRange(min=180, max=200)

    def test_target_kg_per_ha_is_the_farmland_average(self) -> None:
        """
        Test that target.kg_per_ha is the target kg divided by the
        farmland's size, 0.0 when the farmland has no size.
        """
        target = _spelt_53().target()
        assert target.kg_per_ha == pytest.approx(target.kg / 4.44, rel=TOLERANCE)

        crop = _Crop(nitrogen_targets={"loam": 100})
        no_size_target = NitrogenCalculator(crop, _Farmland({"loam": 100.0}, 0.0)).target()
        assert no_size_target.kg_per_ha == 0.0

    def test_build_plan_with_no_nitrogen_targets_needs_no_nitrogen(self) -> None:
        """
        Test that a crop with no nitrogen targets (e.g. peas, soybeans)
        needs no nitrogen: a 0 kg target and no layers.
        """
        crop = _Crop(nitrogen_targets=None)
        calculator = NitrogenCalculator(crop, _Farmland({"loam": 100.0}, 10.0))

        plan = calculator.build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
        )

        assert plan.target_kg == 0
        assert plan.layers == []
        assert plan.balance_kg == 0


class TestNitrogenCredits:
    def test_both_credits_reduce_triticale_70_to_apply_total(self) -> None:
        """
        Test that chopped straw and cover crop credits together bring
        farmland #70's zones to 100/120/140 kg/ha, a 362 kg total to apply,
        matching the spec's worked figure.
        """
        calculator = _triticale_70()
        plan = calculator.build_plan(
            chopped_straw=True,
            cover_crop=True,
            passes=[NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
        )

        assert plan.credits.kg_per_ha == 50.0
        assert plan.layers[0].total_kg == pytest.approx(362, rel=TOLERANCE)


class TestNitrogenOrganicLayer:
    def test_default_manure_layer_for_spelt_53(self) -> None:
        """
        Test that farmland #53's default manure layer matches the spec's
        worked figures: 245 kg / 35,019 L, shown as a 40-80 kg/ha range
        (sandy loam excluded, under 5% share).
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        organic = plan.layers[0]

        assert organic.total_kg == pytest.approx(245, rel=TOLERANCE)
        assert organic.liters == pytest.approx(35019, rel=TOLERANCE)
        assert organic.kg_per_ha_range == RateRange(min=40, max=80)

    def test_default_slurry_layer_for_triticale_70(self) -> None:
        """
        Test that farmland #70's default slurry layer matches the spec's
        worked figures: 171 kg / 42,671 L.
        """
        plan = _triticale_70().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.SLURRY),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        organic = plan.layers[0]

        assert organic.total_kg == pytest.approx(171, rel=TOLERANCE)
        assert organic.liters == pytest.approx(42671, rel=TOLERANCE)

    def test_organic_average_override_scales_and_caps_per_zone(self) -> None:
        """
        Test that editing the organic average scales every zone's default
        rate by (new average / default average), then caps each zone at
        its target: a two-zone farmland with equal targets and a higher
        new average should scale the lower-rate zone up but cap the
        higher-rate zone at its target.
        """
        crop = _Crop(nitrogen_targets={"loamy_sand": 100, "loam": 100})
        calculator = NitrogenCalculator(crop, _Farmland({"loamy_sand": 50.0, "loam": 50.0}, 10.0))

        plan = calculator.build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE, average_kg_per_ha=90),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        organic = plan.layers[0]

        assert organic.kg_per_ha_range == RateRange(min=60, max=100)
        assert organic.total_kg == pytest.approx(800)


class TestNitrogenTopUpLayer:
    def test_default_liquid_top_up_layer_for_spelt_53(self) -> None:
        """
        Test that farmland #53's top-up layer, after the default manure
        layer, matches the spec's worked figures: 211 kg / 601 L, shown as
        a 40-60 kg/ha range.
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        top_up = plan.layers[1]

        assert top_up.total_kg == pytest.approx(211, rel=TOLERANCE)
        assert top_up.liters == pytest.approx(601, rel=TOLERANCE)
        assert top_up.kg_per_ha_range == RateRange(min=40, max=60)

    def test_top_up_cost_uses_the_liquid_fertilizer_price(self) -> None:
        """
        Test that the top-up layer's cost is its litres times the liquid
        fertiliser price per litre (the base price in game_values).
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        top_up = plan.layers[1]

        assert top_up.cost == pytest.approx(top_up.liters * 1.60)


class TestNitrogenPlanTotals:
    def test_in_place_and_balance_reflect_only_applied_layers(self) -> None:
        """
        Test that in_place_kg counts credits plus only applied layers, and
        balance_kg is the target minus credits minus those applied
        layers, not minus what is still planned.
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE, applied=True),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER, applied=False),
            ],
        )

        organic_total = plan.layers[0].total_kg
        assert plan.in_place_kg == pytest.approx(organic_total)
        assert plan.balance_kg == pytest.approx(plan.target_kg - organic_total)

    def test_balance_is_full_target_when_no_layer_is_applied(self) -> None:
        """
        Test that a plan with no applied layers has a balance equal to
        the full target (minus credits).
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(source=NitrogenSource.MANURE),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )

        assert plan.balance_kg == pytest.approx(plan.target_kg)


class TestNitrogenFixedAppliedLayer:
    def test_fixed_kg_per_zone_layer_keeps_its_exact_applied_rates(self) -> None:
        """
        Test that a layer with a fixed per-zone rate uses that rate
        exactly, rather than scaling or capping it against the farmland's
        current target.
        """
        plan = _spelt_53().build_plan(
            chopped_straw=False,
            cover_crop=False,
            passes=[
                NitrogenLayerSpec(
                    source=NitrogenSource.MANURE,
                    applied=True,
                    fixed_kg_per_zone=SoilTypeValues(loamy_sand=30, sandy_loam=30, loam=30),
                ),
                NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
            ],
        )
        organic, top_up = plan.layers

        assert organic.kg_per_ha_range == RateRange(min=30, max=30)
        assert organic.total_kg == pytest.approx(30 * 4.44, rel=TOLERANCE)
        assert top_up.total_kg == pytest.approx(plan.target_kg - organic.total_kg, rel=TOLERANCE)

    def test_fixed_layer_amount_is_unaffected_by_credit_changes(self) -> None:
        """
        Test that a fixed applied layer's amount stays the same when
        credits change (e.g. chopped straw toggled on), and only the
        unapplied top-up layer absorbs the difference.
        """
        fixed_rates = SoilTypeValues(loamy_sand=30, sandy_loam=30, loam=30)
        passes = [
            NitrogenLayerSpec(
                source=NitrogenSource.MANURE, applied=True, fixed_kg_per_zone=fixed_rates
            ),
            NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER),
        ]

        without_credit = _spelt_53().build_plan(
            chopped_straw=False, cover_crop=False, passes=passes
        )
        with_credit = _spelt_53().build_plan(chopped_straw=True, cover_crop=False, passes=passes)

        assert with_credit.layers[0].total_kg == pytest.approx(without_credit.layers[0].total_kg)
        assert with_credit.layers[1].total_kg < without_credit.layers[1].total_kg


class TestNitrogenEditingHelpers:
    def test_clamp_average_keeps_value_within_bounds(self) -> None:
        """
        Test that clamp_average clamps a value between 0 and the target
        average.
        """
        assert NitrogenCalculator.clamp_average(150, 100) == 100
        assert NitrogenCalculator.clamp_average(-10, 100) == 0
        assert NitrogenCalculator.clamp_average(50, 100) == 50

    def test_organic_average_for_top_up_edit_derives_the_remaining_average(self) -> None:
        """
        Test that editing the top-up average derives the organic average
        as (target average - credits - new top-up average).
        """
        calculator = _spelt_53()
        implied = calculator.organic_average_for_top_up_edit(
            target_average_kg_per_ha=100, credits_per_ha=0, new_top_up_average=30
        )

        assert implied == 70

    def test_layer_averages_derives_organic_average_from_a_top_up_edit(self) -> None:
        """
        Test that layer_averages derives the organic average from an
        edited top-up average, and always stores None for the top-up layer.
        """
        calculator = _spelt_53()
        credits = NitrogenCredits(kg_per_ha=0.0, total_kg=0.0)
        layers = [
            PlannedLayer(role=LayerRole.ORGANIC, source=NitrogenSource.MANURE, kg_per_ha=None),
            PlannedLayer(
                role=LayerRole.TOP_UP, source=NitrogenSource.LIQUID_FERTILIZER, kg_per_ha=30
            ),
        ]

        organic, top_up = calculator.layer_averages(layers, credits, applied_kg=0.0)

        target_average = calculator.target().kg_per_ha
        assert organic == pytest.approx(target_average - 30, rel=TOLERANCE)
        assert top_up is None

    def test_layer_averages_clamps_an_organic_average_to_whats_available(self) -> None:
        """
        Test that layer_averages clamps a requested organic average to the
        target average when no top-up edit overrides it.
        """
        calculator = _spelt_53()
        credits = NitrogenCredits(kg_per_ha=0.0, total_kg=0.0)
        layers = [
            PlannedLayer(role=LayerRole.ORGANIC, source=NitrogenSource.MANURE, kg_per_ha=1000),
            PlannedLayer(
                role=LayerRole.TOP_UP, source=NitrogenSource.LIQUID_FERTILIZER, kg_per_ha=None
            ),
        ]

        organic, top_up = calculator.layer_averages(layers, credits, applied_kg=0.0)

        assert organic == pytest.approx(calculator.target().kg_per_ha, rel=TOLERANCE)
        assert top_up is None

    def test_layer_averages_is_none_for_an_organic_layer_with_no_override(self) -> None:
        """
        Test that layer_averages stores None for an organic layer with no
        requested average and no top-up override, so the default is used.
        """
        calculator = _spelt_53()
        credits = NitrogenCredits(kg_per_ha=0.0, total_kg=0.0)
        layers = [
            PlannedLayer(role=LayerRole.ORGANIC, source=NitrogenSource.MANURE, kg_per_ha=None),
            PlannedLayer(
                role=LayerRole.TOP_UP, source=NitrogenSource.LIQUID_FERTILIZER, kg_per_ha=None
            ),
        ]

        organic, top_up = calculator.layer_averages(layers, credits, applied_kg=0.0)

        assert organic is None
        assert top_up is None
