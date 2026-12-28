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

    def test_last_limed_is_the_latest_earlier_season_with_a_limed_event(
        self, limed_season_farmlands: list[SeasonFarmland]
    ) -> None:
        """
        Test that last_limed is the number of the latest earlier season with a 'limed' event.

        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons, limed in season 1
        """
        assert limed_season_farmlands[3].last_limed == 1

    def test_last_limed_ignores_the_season_itself(
        self, limed_season_farmlands: list[SeasonFarmland]
    ) -> None:
        """
        Test that last_limed is None when the only 'limed' event is in the season itself.

        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons, limed in season 1
        """
        assert limed_season_farmlands[0].last_limed is None

    def test_previous_is_the_farmlands_season_numbered_one_lower(
        self, limed_season_farmlands: list[SeasonFarmland]
    ) -> None:
        """
        Test that previous is the farmland's season numbered one lower.

        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons, limed in season 1
        """
        assert limed_season_farmlands[2].previous is limed_season_farmlands[1]

    @pytest.mark.parametrize(
        "index, expected",
        [(0, True), (1, True), (2, False), (3, False)],
    )
    def test_is_cropped_is_true_only_for_a_crop_that_is_not_fallow(
        self, limed_season_farmlands: list[SeasonFarmland], index: int, expected: bool
    ) -> None:
        """
        Test that is_cropped is True with a crop, and False when fallow or with no crop.

        :param limed_season_farmlands: (list[SeasonFarmland]) wheat, wheat, fallow, then no crop
        :param index: (int) which season to check
        :param expected: (bool) the expected is_cropped
        """
        assert limed_season_farmlands[index].is_cropped is expected

    @pytest.mark.parametrize("index, expected", [(0, True), (1, False), (3, True)])
    def test_can_record_in_a_planned_season_waits_for_the_previous_crop_to_finish(
        self, limed_season_farmlands: list[SeasonFarmland], index: int, expected: bool
    ) -> None:
        """
        Test that can_record in a planned season is True with no previous season or a finished one.

        :param limed_season_farmlands: (list[SeasonFarmland]) four planned seasons, limed in season 1
        :param index: (int) which season to check
        :param expected: (bool) the expected can_record
        """
        assert limed_season_farmlands[index].can_record is expected
