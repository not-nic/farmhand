"""
Unit Tests for the LimePlanService.
"""

from src.api.core.db.models import SeasonFarmland
from src.api.services.planning import LimePlanService


class TestLimePlanService:
    def test_harvests_since_limed_ignores_fallow_and_cropless_seasons(
        self, limed_season_farmlands: list[SeasonFarmland]
    ) -> None:
        """
        Test that harvests since liming skip fallow and cropless seasons, up to the given season.

        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons, limed in season 1
        """
        assert LimePlanService().harvests_since_limed(limed_season_farmlands[3]) == 2
