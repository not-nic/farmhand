"""
Unit Tests for the SeasonFarmland model.
"""

from datetime import datetime
from uuid import uuid4

import pytest

from src.api.core.db.models.seasons import SeasonFarmland


def _card(**kwargs) -> SeasonFarmland:
    """
    Build a card with no recorded progress, overriding the given fields.
    :param kwargs: fields to override on the card.
    :return: (SeasonFarmland) the built card.
    """
    return SeasonFarmland(season_id=uuid4(), farmland_id=uuid4(), **kwargs)


class TestSeasonFarmlandIsUntouched:
    def test_empty_is_true_for_a_fresh_card(self):
        """
        Test that empty is True when the card has no recorded progress.
        """
        assert _card().empty is True

    @pytest.mark.parametrize(
        "field, value",
        [
            ("crop_id", 1),
            ("cover_crop", "Mustard"),
            ("limed", True),
            ("slurry", True),
            ("manure", True),
            ("plowed", True),
            ("needs_plowing", True),
            ("notes", "Sown already."),
            ("harvested_at", datetime.now()),
        ],
    )
    def test_empty_is_false_when_a_field_has_progress(
        self, field: str, value: object
    ) -> None:
        """
        Test that empty is False when a single progress field is set.
        :param field: (str) the field to set.
        :param value: (object) the value to set it to.
        """
        card = _card(**{field: value})
        assert card.empty is False
