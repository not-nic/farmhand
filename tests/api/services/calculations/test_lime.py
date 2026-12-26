"""
Python module containing unit tests for the lime calculator.
"""

import pytest

from src.api.services.calculations.game_values import LIME_PRICE_PER_LITER
from src.api.services.calculations.lime import LimeCalculator, LimeHistory, LimeStatus


@pytest.mark.usefixtures("db", "unit_test_user")
class TestLimeCalculator:
    def test_next_due_season_after_the_light_intervals_harvests(
        self, precision_farming_farmlands
    ) -> None:
        """
        Test that lime is due next season when a light farmland reaches three harvests.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        """
        light_farmland = precision_farming_farmlands[0]
        calculator = LimeCalculator(light_farmland)

        assert (
            calculator.next_due_season(4, 2, limed_this_season=False, harvest_this_season=True) == 5
        )

    def test_next_due_season_uses_the_heavy_intervals_fewer_harvests(
        self, precision_farming_farmlands
    ) -> None:
        """
        Test that lime is due next season when a heavy farmland reaches two harvests.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        """
        heavy_farmland = precision_farming_farmlands[2]
        calculator = LimeCalculator(heavy_farmland)

        assert (
            calculator.next_due_season(4, 1, limed_this_season=False, harvest_this_season=True) == 5
        )

    def test_next_due_season_pushed_back_by_a_fallow_season(
        self, precision_farming_farmlands
    ) -> None:
        """
        Test that lime is due a season later when this season has no harvest.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        """
        light_farmland = precision_farming_farmlands[0]
        calculator = LimeCalculator(light_farmland)

        assert (
            calculator.next_due_season(4, 2, limed_this_season=False, harvest_this_season=False)
            == 6
        )

    def test_next_due_season_restarts_the_count_when_limed_this_season(
        self, precision_farming_farmlands
    ) -> None:
        """
        Test that a lime event this season restarts the count from this season's harvest.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        """
        light_farmland = precision_farming_farmlands[0]
        calculator = LimeCalculator(light_farmland)

        assert (
            calculator.next_due_season(4, 3, limed_this_season=True, harvest_this_season=True) == 7
        )

    def test_next_due_season_is_none_with_no_lime_record(self, precision_farming_farmlands) -> None:
        """
        Test that there's no next due season without a lime record.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        """
        light_farmland = precision_farming_farmlands[0]
        calculator = LimeCalculator(light_farmland)

        assert (
            calculator.next_due_season(4, None, limed_this_season=False, harvest_this_season=True)
            is None
        )

    @pytest.mark.parametrize(
        "harvests_since_limed, limed_this_season, expected_status",
        [
            (3, False, LimeStatus.DUE),
            (2, False, LimeStatus.NOT_DUE),
            (3, True, LimeStatus.LIMED),
        ],
    )
    def test_build_plan_status(
        self, precision_farming_farmlands, harvests_since_limed, limed_this_season, expected_status
    ) -> None:
        """
        Test the lime plan's status for the harvests since liming.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        :param harvests_since_limed: (int) harvests since the farmland was last limed
        :param limed_this_season: (bool) whether the farmland has been limed this season
        :param expected_status: (LimeStatus) the expected plan status
        """
        light_farmland = precision_farming_farmlands[0]
        plan = LimeCalculator(light_farmland).build_plan(harvests_since_limed, limed_this_season)

        assert plan.status == expected_status

    @pytest.mark.parametrize("limed_this_season", [False, True])
    def test_build_plan_cost_is_the_field_total_litres_at_the_lime_price(
        self, precision_farming_farmlands, limed_this_season
    ) -> None:
        """
        Test that the lime cost is the field total litres at the lime price, whatever the status.

        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands
        :param limed_this_season: (bool) whether the farmland has been limed this season
        """
        light_farmland = precision_farming_farmlands[0]
        plan = LimeCalculator(light_farmland).build_plan(3, limed_this_season)

        assert plan.cost == pytest.approx(plan.field_total_liters * LIME_PRICE_PER_LITER)

    def test_history_counts_harvests_since_lime_ignoring_fallow_and_cropless_seasons(
        self, limed_season_farmlands
    ) -> None:
        """
        Test that history counts harvests since liming, skipping fallow and cropless seasons.

        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons, limed in season 1
        """
        history = LimeCalculator.history(limed_season_farmlands, season_number=5)

        assert history == LimeHistory(harvests_since_limed=2, limed_season_number=1)
