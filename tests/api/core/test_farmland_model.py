"""
Unit Tests for the Farmland model.
"""

from uuid import uuid4

from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.seasons import Season


def _farmland(number: int = 1, owned: bool = True, **kwargs) -> Farmland:
    """
    Build an owned, unlinked farmland, overriding the given fields.
    :param number: (int) the farmland's number.
    :param owned: (bool) whether the farmland is owned.
    :param kwargs: other fields to override on the farmland.
    :return: (Farmland) the built farmland.
    """
    return Farmland(farm_id=uuid4(), number=number, owned=owned, **kwargs)


class TestFarmlandCanJoinCombinedField:
    def test_can_join_combined_field_is_true_for_an_owned_free_farmland(self):
        """
        Test that can_join_combined_field is True for an owned farmland with
        no combined-field links.
        """
        assert _farmland().can_join_combined_field is True

    def test_can_join_combined_field_is_false_for_an_unowned_farmland(self):
        """
        Test that can_join_combined_field is False when the farmland isn't owned.
        """
        assert _farmland(owned=False).can_join_combined_field is False

    def test_can_join_combined_field_is_false_for_a_member_farmland(self):
        """
        Test that can_join_combined_field is False when the farmland is
        already a member of a combined field.
        """
        assert _farmland(combined_into_id=uuid4()).can_join_combined_field is False

    def test_can_join_combined_field_is_false_for_a_main_farmland(self):
        """
        Test that can_join_combined_field is False when the farmland is
        itself a main farmland with members.
        """
        farmland = _farmland()
        farmland.members = [_farmland(number=2)]

        assert farmland.can_join_combined_field is False

    def test_active_season_is_the_farmlands_season_in_the_active_season(
        self, farmland_in_active_season: Farmland, precision_farming_season: Season
    ) -> None:
        """
        Test that active_season is the farmland's season in the farm's active season.

        :param farmland_in_active_season: (Farmland) a farmland with its seasons loaded
        :param precision_farming_season: (Season) the active season
        """
        assert farmland_in_active_season.active_season.season_id == precision_farming_season.id
