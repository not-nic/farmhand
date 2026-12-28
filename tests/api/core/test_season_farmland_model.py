"""
Unit Tests for the SeasonFarmland model.
"""

from datetime import datetime
from uuid import uuid4

import pytest

from src.api.constants import FieldEventKind
from src.api.core.db.models import Crop
from src.api.core.db.models.seasons import NitrogenLayer, SeasonFarmland, SeasonFarmlandEvent
from src.api.services.calculations.game_values import LayerRole, NitrogenSource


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
            ("cover_crop_id", 1),
            ("chopped_straw", True),
            ("fallow", True),
            ("notes", "Sown already."),
            ("ph", {"loam": 6.0}),
            ("harvested_at", datetime.now()),
        ],
    )
    def test_empty_is_false_when_a_field_has_progress(self, field: str, value: object) -> None:
        """
        Test that empty is False when a single progress field is set.
        :param field: (str) the field to set.
        :param value: (object) the value to set it to.
        """
        card = _card(**{field: value})
        assert card.empty is False

    def test_empty_is_false_when_an_event_is_recorded(self) -> None:
        """
        Test that empty is False when the card has a recorded event.
        """
        card = _card(events=[SeasonFarmlandEvent(kind=FieldEventKind.PLOWED)])
        assert card.empty is False

    def test_empty_is_false_when_a_nitrogen_layer_is_stored(self) -> None:
        """
        Test that empty is False when the card has a stored nitrogen layer.
        """
        card = _card(
            layers=[
                NitrogenLayer(role=LayerRole.ORGANIC, pass_number=1, source=NitrogenSource.SLURRY)
            ]
        )
        assert card.empty is False

    def test_has_root_crop_is_true_when_the_crop_is_a_root_crop(self) -> None:
        """
        Test that has_root_crop is True when the card's crop is a root crop.
        """
        card = _card(crop=Crop(root_crop=True))
        assert card.has_root_crop is True

    def test_has_root_crop_is_false_with_no_crop(self) -> None:
        """
        Test that has_root_crop is False when the card has no crop assigned.
        """
        assert _card().has_root_crop is False

    def test_applied_nitrogen_events_maps_a_layer_id_to_its_event(self) -> None:
        """
        Test that applied_nitrogen_events maps an applied layer's id to the
        event that applied it.
        """
        layer_id = uuid4()
        event = SeasonFarmlandEvent(
            kind=FieldEventKind.NITROGEN_APPLIED, payload={"layer_id": str(layer_id)}
        )
        card = _card(events=[event])
        assert card.applied_nitrogen_events == {layer_id: event}

    def test_applied_nitrogen_events_ignores_other_event_kinds(self) -> None:
        """
        Test that applied_nitrogen_events ignores events that aren't nitrogen applications.
        """
        card = _card(events=[SeasonFarmlandEvent(kind=FieldEventKind.PLOWED)])
        assert card.applied_nitrogen_events == {}

    def test_limed_this_season_is_true_when_a_limed_event_is_recorded(self) -> None:
        """
        Test that limed_this_season is True when a 'limed' event is recorded.
        """
        card = _card(events=[SeasonFarmlandEvent(kind=FieldEventKind.LIMED)])
        assert card.limed_this_season is True

    def test_limed_this_season_is_false_with_no_limed_event(self) -> None:
        """
        Test that limed_this_season is False when no 'limed' event is recorded.
        """
        assert _card().limed_this_season is False
