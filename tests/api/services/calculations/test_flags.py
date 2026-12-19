"""
Flag calculator unit tests, per the flags table in the Seasons Planning
Table Update doc.
"""

from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.flags import FieldEventKind, FlagCalculator, FlagKind, FlagState
from src.api.services.calculations.game_values import (
    NITROGEN_SOURCE_VALUES,
    LayerRole,
    NitrogenSource,
)
from src.api.services.calculations.lime import LimePlanResult, LimeStatus
from src.api.services.calculations.nitrogen import (
    NitrogenCredits,
    NitrogenLayer,
    NitrogenPlanResult,
)
from src.api.services.calculations.soil_zones import RateRange


def _lime_result(status: LimeStatus, harvests_since_limed: int | None = 3) -> LimePlanResult:
    return LimePlanResult(
        status=status,
        ph_drop_range=RateRange(0.375, 0.75),
        rate_range=RateRange(2190, 4380),
        field_total_liters=13378.0,
        ideal_ph_range=RateRange(6.0, 6.75),
        harvests_since_limed=harvests_since_limed,
    )


def _layer(
    source: NitrogenSource, total_kg: float = 100.0, applied: bool = False, pass_number: int = 1
) -> NitrogenLayer:
    role = LayerRole.ORGANIC if NITROGEN_SOURCE_VALUES[source].organic else LayerRole.TOP_UP
    rate = total_kg / 10
    return NitrogenLayer(
        role=role,
        pass_number=pass_number,
        source=source,
        kg_per_ha=rate,
        kg_per_ha_range=RateRange(rate, rate),
        total_kg=total_kg,
        kg_per_zone=SoilTypeValues(loam=rate),
        liters=0.0,
        liters_per_ha_range=RateRange(0.0, 0.0),
        cost=0.0,
        applied=applied,
    )


def _nitrogen_result(layers: list[NitrogenLayer], target_kg: float = 300.0) -> NitrogenPlanResult:
    return NitrogenPlanResult(
        target_kg=target_kg,
        target_range=RateRange(target_kg, target_kg),
        credits=NitrogenCredits(kg_per_ha=0.0, total_kg=0.0),
        layers=layers,
    )


class TestPlowFlag:
    def test_plow_required_when_previous_crop_is_a_root_crop(self) -> None:
        """
        Test that the plow flag is required when the previous season's
        crop is a root crop and no plowed event is recorded.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=True,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
        )
        plow = next(flag for flag in flags if flag.kind == FlagKind.PLOW)

        assert plow.state == FlagState.REQUIRED

    def test_plow_not_required_when_previous_crop_is_not_a_root_crop(self) -> None:
        """
        Test that the plow flag is not required when the previous
        season's crop isn't a root crop.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
        )
        plow = next(flag for flag in flags if flag.kind == FlagKind.PLOW)

        assert plow.state == FlagState.NOT_REQUIRED

    def test_plow_done_when_a_plowed_event_is_recorded(self) -> None:
        """
        Test that the plow flag reports done once a plowed event exists
        for this season, even though the previous crop is a root crop.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=True,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.PLOWED},
        )
        plow = next(flag for flag in flags if flag.kind == FlagKind.PLOW)

        assert plow.state == FlagState.DONE


class TestNoCrop:
    def test_no_flags_with_no_crop(self) -> None:
        """
        Test that a season with no crop (or a fallow season) has no flags,
        even when the plow and lime work would otherwise be due.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=True,
            needs_rolling=False,
            has_crop=False,
            recorded_events={FieldEventKind.PLOWED},
            lime_result=_lime_result(LimeStatus.DUE),
            nitrogen=_nitrogen_result([_layer(NitrogenSource.SLURRY)]),
        )

        assert flags == []


class TestSowFlag:
    def test_sow_required_when_a_crop_is_assigned(self) -> None:
        """
        Test that the sow flag is required once the season has a crop and
        no sown event is recorded.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
        )
        sow = next(flag for flag in flags if flag.kind == FlagKind.SOW)

        assert sow.state == FlagState.REQUIRED

    def test_sow_done_when_a_sown_event_is_recorded(self) -> None:
        """
        Test that the sow flag reports done once a sown event exists.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.SOWN},
        )
        sow = next(flag for flag in flags if flag.kind == FlagKind.SOW)

        assert sow.state == FlagState.DONE


class TestRollFlag:
    def test_roll_required_when_the_crop_needs_rolling(self) -> None:
        """
        Test that the roll flag is required, with the crop's name in the
        reason, when the season's crop needs rolling and no rolled event is
        recorded.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=True,
            has_crop=True,
            recorded_events=set(),
            crop_name="Canola",
        )
        roll = next(flag for flag in flags if flag.kind == FlagKind.ROLL)

        assert roll.state == FlagState.REQUIRED
        assert roll.reason == "Canola needs rolling after sowing"

    def test_roll_done_when_a_rolled_event_is_recorded(self) -> None:
        """
        Test that the roll flag reports done once a rolled event exists
        for this season, even though the crop needs rolling.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=True,
            has_crop=True,
            recorded_events={FieldEventKind.ROLLED},
            crop_name="Canola",
        )
        roll = next(flag for flag in flags if flag.kind == FlagKind.ROLL)

        assert roll.state == FlagState.DONE

    def test_roll_not_required_when_the_crop_does_not_need_rolling(self) -> None:
        """
        Test that the roll flag isn't required when the season's crop
        doesn't need rolling.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            crop_name="Wheat",
        )
        roll = next(flag for flag in flags if flag.kind == FlagKind.ROLL)

        assert roll.state == FlagState.NOT_REQUIRED


class TestLimeFlag:
    def test_lime_omitted_on_base_game_farms(self) -> None:
        """
        Test that the lime flag is left out entirely when no lime result
        is given, i.e. on a base game farm.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            lime_result=None,
        )

        assert all(flag.kind != FlagKind.LIME for flag in flags)

    def test_lime_required_when_due(self) -> None:
        """
        Test that the lime flag is required when the lime plan reports due.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            lime_result=_lime_result(LimeStatus.DUE),
        )
        lime = next(flag for flag in flags if flag.kind == FlagKind.LIME)

        assert lime.state == FlagState.REQUIRED

    def test_lime_not_required_when_not_due(self) -> None:
        """
        Test that the lime flag isn't required when the lime plan reports
        not due.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            lime_result=_lime_result(LimeStatus.NOT_DUE),
        )
        lime = next(flag for flag in flags if flag.kind == FlagKind.LIME)

        assert lime.state == FlagState.NOT_REQUIRED
        assert lime.reason == "Lime not due"

    def test_lime_done_when_a_limed_event_is_recorded(self) -> None:
        """
        Test that the lime flag reports done once a limed event exists
        for this season.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.LIMED},
            lime_result=_lime_result(LimeStatus.DUE),
        )
        lime = next(flag for flag in flags if flag.kind == FlagKind.LIME)

        assert lime.state == FlagState.DONE


class TestSprayFlag:
    def test_spray_required_by_default_with_a_crop_assigned(self) -> None:
        """
        Test that the spray flag is required by default once a crop is
        assigned, with no plowed or sprayed event recorded. An organic
        farmland shows the same requirement as a weed flag instead.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False, needs_rolling=False, has_crop=True, recorded_events=set()
        )
        spray = next(flag for flag in flags if flag.kind == FlagKind.SPRAY)

        assert spray.state == FlagState.REQUIRED

        organic_flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            organic=True,
        )
        weed = next(flag for flag in organic_flags if flag.kind == FlagKind.WEED)

        assert weed.state == FlagState.REQUIRED
        assert weed.reason == "Weed before weeds take hold"
        assert all(flag.kind != FlagKind.SPRAY for flag in organic_flags)

    def test_spray_not_required_after_plowing(self) -> None:
        """
        Test that the spray flag isn't required once a plowed event is
        recorded this season, since a plowed and sown field doesn't grow
        weeds. An organic farmland's weed flag is not required for the
        same reason.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.PLOWED},
        )
        spray = next(flag for flag in flags if flag.kind == FlagKind.SPRAY)

        assert spray.state == FlagState.NOT_REQUIRED
        assert spray.reason == "Plowed this season, so no weeds"

        organic_flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.PLOWED},
            organic=True,
        )
        weed = next(flag for flag in organic_flags if flag.kind == FlagKind.WEED)

        assert weed.state == FlagState.NOT_REQUIRED
        assert weed.reason == "Plowed this season, so no weeds"

    def test_spray_done_when_a_spray_event_is_recorded(self) -> None:
        """
        Test that the spray flag reports done once a spray event exists
        for this season. An organic farmland's weed flag reports done
        from either a weeded event, or a sprayed event recorded before
        the field was marked organic.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.SPRAYED},
        )
        spray = next(flag for flag in flags if flag.kind == FlagKind.SPRAY)

        assert spray.state == FlagState.DONE

        weeded_flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.WEEDED},
            organic=True,
        )
        weed = next(flag for flag in weeded_flags if flag.kind == FlagKind.WEED)

        assert weed.state == FlagState.DONE
        assert weed.reason == "Weeded"

        sprayed_flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events={FieldEventKind.SPRAYED},
            organic=True,
        )
        weed_from_spray = next(flag for flag in sprayed_flags if flag.kind == FlagKind.WEED)

        assert weed_from_spray.state == FlagState.DONE
        assert weed_from_spray.reason == "Weeded"


class TestFertiliserFlags:
    def test_organic_fertiliser_required_when_a_layer_is_planned(self) -> None:
        """
        Test that the organic fertiliser flag is required when the plan
        has an unapplied organic-source layer with a positive total.
        """
        nitrogen = _nitrogen_result([_layer(NitrogenSource.SLURRY, total_kg=200)])
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)

        assert flag.state == FlagState.REQUIRED
        assert flag.reason == "Slurry planned"

    def test_organic_fertiliser_reason_lists_every_organic_source(self) -> None:
        """
        Test that the organic fertiliser flag's reason lists every planned
        organic source when there's more than one organic layer.
        """
        nitrogen = _nitrogen_result(
            [
                _layer(NitrogenSource.SLURRY, total_kg=100, pass_number=1),
                _layer(NitrogenSource.MANURE, total_kg=50, pass_number=2),
            ]
        )
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)

        assert flag.reason == "Slurry + manure planned"

    def test_organic_fertiliser_done_once_every_organic_layer_is_applied(self) -> None:
        """
        Test that the organic fertiliser flag reports done once every
        organic-source layer in the plan has been applied.
        """
        nitrogen = _nitrogen_result(
            [
                _layer(NitrogenSource.SLURRY, total_kg=200, applied=True),
                _layer(NitrogenSource.LIQUID_FERTILIZER, total_kg=50, applied=False, pass_number=2),
            ]
        )
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)

        assert flag.state == FlagState.DONE
        assert flag.reason == "Applied"

    def test_organic_fertiliser_not_required_with_no_organic_layer(self) -> None:
        """
        Test that the organic fertiliser flag isn't required when the
        plan has no organic-source layer.
        """
        nitrogen = _nitrogen_result([_layer(NitrogenSource.LIQUID_FERTILIZER, total_kg=200)])
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)

        assert flag.state == FlagState.NOT_REQUIRED

    def test_mineral_fertiliser_required_when_a_layer_is_planned(self) -> None:
        """
        Test that the mineral fertiliser flag is required when the plan
        has an unapplied fertiliser-source layer with a positive total.
        """
        nitrogen = _nitrogen_result([_layer(NitrogenSource.LIQUID_FERTILIZER, total_kg=150)])
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.MINERAL_FERTILISER)

        assert flag.state == FlagState.REQUIRED
        assert flag.reason == "Liquid fertiliser planned"

    def test_mineral_fertiliser_done_once_applied(self) -> None:
        """
        Test that the mineral fertiliser flag reports done once its
        fertiliser-source layer has been applied.
        """
        nitrogen = _nitrogen_result(
            [_layer(NitrogenSource.LIQUID_FERTILIZER, total_kg=150, applied=True)]
        )
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == FlagKind.MINERAL_FERTILISER)

        assert flag.state == FlagState.DONE

    def test_both_fertiliser_flags_not_required_when_no_nitrogen_needed(self) -> None:
        """
        Test that both fertiliser flags are not required when the crop
        needs no nitrogen (an empty plan with a 0 kg target).
        """
        nitrogen = _nitrogen_result([], target_kg=0.0)
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        organic = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)
        mineral = next(flag for flag in flags if flag.kind == FlagKind.MINERAL_FERTILISER)

        assert organic.state == FlagState.NOT_REQUIRED
        assert organic.reason == "No nitrogen needed"
        assert mineral.state == FlagState.NOT_REQUIRED
        assert mineral.reason == "No nitrogen needed"

    def test_fertiliser_flags_omitted_without_a_nitrogen_plan(self) -> None:
        """
        Test that the fertiliser flags are left out entirely when no
        nitrogen plan is given, i.e. on a base game farm.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=None,
        )

        assert all(
            flag.kind not in (FlagKind.ORGANIC_FERTILISER, FlagKind.MINERAL_FERTILISER)
            for flag in flags
        )


class TestFlagOrder:
    def test_every_flag_is_built_on_a_precision_farming_season(self) -> None:
        """
        Test that every flag kind is built when given a lime result and a nitrogen plan.
        """
        nitrogen = _nitrogen_result([_layer(NitrogenSource.SLURRY, total_kg=100)])
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=True,
            needs_rolling=True,
            has_crop=True,
            recorded_events=set(),
            crop_name="Canola",
            lime_result=_lime_result(LimeStatus.DUE),
            nitrogen=nitrogen,
        )

        assert {flag.kind for flag in flags} == {
            FlagKind.LIME,
            FlagKind.PLOW,
            FlagKind.SOW,
            FlagKind.ROLL,
            FlagKind.SPRAY,
            FlagKind.ORGANIC_FERTILISER,
            FlagKind.MINERAL_FERTILISER,
        }
