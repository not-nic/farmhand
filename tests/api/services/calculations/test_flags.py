"""
Python module containing unit tests for the flag calculator.
"""

import pytest

from src.api.constants import FieldEventKind
from src.api.services.calculations.flags import FlagCalculator, FlagKind, FlagState
from src.api.services.calculations.game_values import NitrogenSource
from src.api.services.calculations.lime import LimeCalculator
from src.api.services.calculations.nitrogen import NitrogenCalculator, NitrogenLayerSpec


@pytest.mark.usefixtures("db", "unit_test_user")
class TestFlagCalculator:
    def test_no_flags_without_a_crop(self, lime_plan) -> None:
        """
        Test that there are no flags when the season has no crop.

        :param lime_plan: (LimePlanResult) a due lime plan
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=True,
            needs_rolling=False,
            has_crop=False,
            recorded_events={FieldEventKind.PLOWED},
            lime_result=lime_plan,
        )

        assert flags == []

    def test_lime_and_fertiliser_flags_are_omitted_without_their_optional_result(self) -> None:
        """
        Test that the lime and fertiliser flags are left out on a base game farm.
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            lime_result=None,
            nitrogen=None,
        )

        assert {flag.kind for flag in flags}.isdisjoint(
            {FlagKind.LIME, FlagKind.ORGANIC_FERTILISER, FlagKind.MINERAL_FERTILISER}
        )

    @pytest.mark.parametrize(
        "previous_crop_root_crop, recorded_events, expected_state",
        [
            (True, set(), FlagState.REQUIRED),
            (False, set(), FlagState.NOT_REQUIRED),
            (True, {FieldEventKind.PLOWED}, FlagState.DONE),
        ],
    )
    def test_plow_flag_state(
        self, previous_crop_root_crop, recorded_events, expected_state
    ) -> None:
        """
        Test the plow flag's state for the previous crop and a plowed event.

        :param previous_crop_root_crop: (bool) whether the previous season's crop was a root crop
        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_state: (FlagState) the expected plow flag state
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=previous_crop_root_crop,
            needs_rolling=False,
            has_crop=True,
            recorded_events=recorded_events,
        )
        plow = next(flag for flag in flags if flag.kind == FlagKind.PLOW)

        assert plow.state == expected_state

    @pytest.mark.parametrize(
        "recorded_events, expected_state",
        [(set(), FlagState.REQUIRED), ({FieldEventKind.SOWN}, FlagState.DONE)],
    )
    def test_sow_flag_state(self, recorded_events, expected_state) -> None:
        """
        Test the sow flag's state with and without a sown event.

        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_state: (FlagState) the expected sow flag state
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=recorded_events,
        )
        sow = next(flag for flag in flags if flag.kind == FlagKind.SOW)

        assert sow.state == expected_state

    @pytest.mark.parametrize(
        "recorded_events, expected_state",
        [(set(), FlagState.REQUIRED), ({FieldEventKind.COVER_CROP_SOWN}, FlagState.DONE)],
    )
    def test_cover_crop_flag_state(self, recorded_events, expected_state) -> None:
        """
        Test that the cover crop flag is the only flag, with the right state, when there's no main crop.

        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_state: (FlagState) the expected cover crop flag state
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=False,
            recorded_events=recorded_events,
            has_cover_crop=True,
        )

        assert [(flag.kind, flag.state) for flag in flags] == [
            (FlagKind.COVER_CROP, expected_state)
        ]

    @pytest.mark.parametrize(
        "needs_rolling, recorded_events, expected_state",
        [
            (True, set(), FlagState.REQUIRED),
            (False, set(), FlagState.NOT_REQUIRED),
            (True, {FieldEventKind.ROLLED}, FlagState.DONE),
        ],
    )
    def test_roll_flag_state(self, needs_rolling, recorded_events, expected_state) -> None:
        """
        Test the roll flag's state for the crop and a rolled event.

        :param needs_rolling: (bool) whether the season's crop needs rolling
        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_state: (FlagState) the expected roll flag state
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=needs_rolling,
            has_crop=True,
            recorded_events=recorded_events,
        )
        roll = next(flag for flag in flags if flag.kind == FlagKind.ROLL)

        assert roll.state == expected_state

    @pytest.mark.parametrize(
        "harvests_since_limed, recorded_events, expected_state",
        [
            (3, set(), FlagState.REQUIRED),
            (1, set(), FlagState.NOT_REQUIRED),
            (3, {FieldEventKind.LIMED}, FlagState.DONE),
        ],
    )
    def test_lime_flag_state(
        self, precision_farming_farmland, harvests_since_limed, recorded_events, expected_state
    ) -> None:
        """
        Test the lime flag's state for the lime plan and a limed event.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param harvests_since_limed: (int) harvests since the farmland was last limed
        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_state: (FlagState) the expected lime flag state
        """
        lime_result = LimeCalculator(precision_farming_farmland).build_plan(
            harvests_since_limed, limed_this_season=False
        )
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=recorded_events,
            lime_result=lime_result,
        )
        lime = next(flag for flag in flags if flag.kind == FlagKind.LIME)

        assert lime.state == expected_state

    @pytest.mark.parametrize(
        "organic, recorded_events, expected_kind, expected_state",
        [
            (False, set(), FlagKind.SPRAY, FlagState.REQUIRED),
            (False, {FieldEventKind.PLOWED}, FlagKind.SPRAY, FlagState.NOT_REQUIRED),
            (False, {FieldEventKind.SPRAYED}, FlagKind.SPRAY, FlagState.DONE),
            (True, set(), FlagKind.WEED, FlagState.REQUIRED),
            (True, {FieldEventKind.PLOWED}, FlagKind.WEED, FlagState.NOT_REQUIRED),
            (True, {FieldEventKind.WEEDED}, FlagKind.WEED, FlagState.DONE),
            (True, {FieldEventKind.SPRAYED}, FlagKind.WEED, FlagState.DONE),
        ],
    )
    def test_spray_or_weed_flag_state(
        self, organic, recorded_events, expected_kind, expected_state
    ) -> None:
        """
        Test that an organic farmland shows a weed flag instead of a spray flag.

        :param organic: (bool) whether the farmland is organic
        :param recorded_events: (set[FieldEventKind]) events recorded for this season
        :param expected_kind: (FlagKind) the flag kind shown for this farmland
        :param expected_state: (FlagState) the expected flag state
        """
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=recorded_events,
            organic=organic,
        )
        flag = next(flag for flag in flags if flag.kind == expected_kind)

        assert flag.state == expected_state

    @pytest.mark.parametrize(
        "crop, passes, expected_kind, expected_state",
        [
            (
                "wheat",
                [NitrogenLayerSpec(source=NitrogenSource.SLURRY)],
                FlagKind.ORGANIC_FERTILISER,
                FlagState.REQUIRED,
            ),
            (
                "wheat",
                [NitrogenLayerSpec(source=NitrogenSource.SLURRY, applied=True)],
                FlagKind.ORGANIC_FERTILISER,
                FlagState.DONE,
            ),
            (
                "wheat",
                [NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
                FlagKind.ORGANIC_FERTILISER,
                FlagState.NOT_REQUIRED,
            ),
            (
                "wheat",
                [NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
                FlagKind.MINERAL_FERTILISER,
                FlagState.REQUIRED,
            ),
            (
                "wheat",
                [NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER, applied=True)],
                FlagKind.MINERAL_FERTILISER,
                FlagState.DONE,
            ),
            (
                "barley",
                [NitrogenLayerSpec(source=NitrogenSource.LIQUID_FERTILIZER)],
                FlagKind.ORGANIC_FERTILISER,
                FlagState.NOT_REQUIRED,
            ),
        ],
    )
    def test_fertiliser_flag_state(
        self, request, precision_farming_farmland, crop, passes, expected_kind, expected_state
    ) -> None:
        """
        Test each fertiliser flag's state for its planned and applied layers.

        :param request: (FixtureRequest) pytest fixture request, to resolve 'crop' by name
        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param crop: (str) the name of the crop fixture to plan nitrogen for
        :param passes: (list[NitrogenLayerSpec]) the layers to plan
        :param expected_kind: (FlagKind) the fertiliser flag kind being checked
        :param expected_state: (FlagState) the expected flag state
        """
        nitrogen = NitrogenCalculator(
            request.getfixturevalue(crop), precision_farming_farmland
        ).build_plan(chopped_straw=False, cover_crop=False, passes=passes)
        flags = FlagCalculator().build_flags(
            previous_crop_root_crop=False,
            needs_rolling=False,
            has_crop=True,
            recorded_events=set(),
            nitrogen=nitrogen,
        )
        flag = next(flag for flag in flags if flag.kind == expected_kind)

        assert flag.state == expected_state
