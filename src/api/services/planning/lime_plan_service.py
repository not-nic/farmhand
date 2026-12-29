"""
Python module containing a Lime Plan Service to plan a farmland's lime from the seasons it has been farmed.
"""

from src.api.core.db.models import SeasonFarmland
from src.api.services.calculations.lime import LimeCalculator, LimePlanResult


class LimePlanService:
    """
    Service for a farmland's lime plan, counting the harvests since it was limed from its loaded seasons.
    """

    def harvests_since_limed(self, season: SeasonFarmland) -> int | None:
        """
        Count the harvests since the farmland was limed or its entered pH was recorded, before this season.

        :param season: (SeasonFarmland) the farmland's season to count up to.
        :return: (int | None) the harvests, None with no lime record or pH.
        """
        seasons = season.farmland.seasons
        last_limed = season.last_limed
        ph_season = max(
            (
                other
                for other in seasons
                if other.ph and (last_limed or 0) < other.number <= season.number
            ),
            key=lambda other: other.number,
            default=None,
        )

        start_number = last_limed
        start_harvests = 0
        if ph_season is not None:
            ph_harvests = LimeCalculator(season.farmland).harvests_from_ph(ph_season.ph)
            if ph_harvests is not None:
                start_number = ph_season.number
                start_harvests = ph_harvests

        if start_number is None:
            return None

        return start_harvests + sum(
            1
            for other in seasons
            if start_number <= other.number < season.number and other.is_cropped
        )

    def plan(self, season: SeasonFarmland) -> LimePlanResult | None:
        """
        Plan a farmland's lime for a season.

        :param season: (SeasonFarmland) the farmland's season to plan.
        :return: (LimePlanResult | None) the lime plan, None on a base game farm.
        """
        if not season.farmland.is_precision_farming:
            return None

        return LimeCalculator(season.farmland).build_plan(
            self.harvests_since_limed(season), season.limed_this_season
        )
