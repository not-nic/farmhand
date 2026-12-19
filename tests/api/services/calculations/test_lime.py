"""
Lime calculator unit tests, using the worked examples from Calculations.md.
"""

from uuid import uuid4

import pytest

from src.api.constants import FieldEventKind
from src.api.core.db.models.seasons import Season, SeasonFarmland, SeasonFarmlandEvent
from src.api.services.calculations.lime import LimeCalculator, LimeHistory, LimeStatus
from src.api.services.calculations.soil_zones import RateRange

TOLERANCE = 0.005


class _Farmland:
    """A minimal stand-in for a Farmland, carrying only its soil split."""

    def __init__(self, field_soil_types: dict[str, float] | None, field_size_ha: float) -> None:
        self.field_soil_types = field_soil_types
        self.field_size_ha = field_size_ha


def _season_farmland(
    number: int, limed: bool = False, crop_id: int | None = 1, fallow: bool = False
) -> SeasonFarmland:
    """Build an in-memory season farmland for a season number, with its lime event, if any."""
    events = [SeasonFarmlandEvent(kind=FieldEventKind.LIMED)] if limed else []
    return SeasonFarmland(
        farmland_id=uuid4(),
        season=Season(number=number),
        crop_id=crop_id,
        fallow=fallow,
        events=events,
    )


def _spelt_53() -> LimeCalculator:
    field_ha = 4.44
    soil_types = {
        "loamy_sand": 2.73 / field_ha * 100,
        "sandy_loam": 0.04 / field_ha * 100,
        "loam": 1.67 / field_ha * 100,
    }
    return LimeCalculator(_Farmland(soil_types, field_ha))


def _triticale_70() -> LimeCalculator:
    field_ha = 3.19
    soil_types = {
        "loamy_sand": 1.30 / field_ha * 100,
        "sandy_loam": 1.63 / field_ha * 100,
        "loam": 0.26 / field_ha * 100,
    }
    return LimeCalculator(_Farmland(soil_types, field_ha))


def _wheat_189() -> LimeCalculator:
    field_ha = 23.22
    soil_types = {
        "sandy_loam": 8.73 / field_ha * 100,
        "loam": 13.55 / field_ha * 100,
        "silty_clay": 0.94 / field_ha * 100,
    }
    return LimeCalculator(_Farmland(soil_types, field_ha))


def _sugar_beet_173() -> LimeCalculator:
    return LimeCalculator(_Farmland({"silty_clay": 100.0}, 2.49))


class TestLimeStatus:
    def test_due_after_the_lime_interval(self) -> None:
        """
        Test that lime is due once the harvests since it was last limed
        reach the farmland's interval: 3 when light-majority, 2 when
        heavy-majority.
        """
        assert _spelt_53()._status(3, limed_this_season=False) == LimeStatus.DUE
        assert _sugar_beet_173()._status(2, limed_this_season=False) == LimeStatus.DUE

    def test_due_with_no_lime_record(self) -> None:
        """
        Test that lime is due straight away when there is no lime record.
        """
        calculator = _spelt_53()
        assert calculator._status(None, limed_this_season=False) == LimeStatus.DUE

    def test_not_due_before_the_lime_interval(self) -> None:
        """
        Test that lime isn't due when fewer harvests than the due interval
        have passed since it was last limed.
        """
        assert _spelt_53()._status(2, limed_this_season=False) == LimeStatus.NOT_DUE
        assert _sugar_beet_173()._status(1, limed_this_season=False) == LimeStatus.NOT_DUE

    def test_limed_this_season_overrides_due(self) -> None:
        """
        Test that a lime event recorded this season reports limed, even
        when the harvest count would otherwise mean it's due.
        """
        calculator = _spelt_53()
        assert calculator._status(3, limed_this_season=True) == LimeStatus.LIMED


class TestNextDueSeason:
    def test_due_the_season_after_the_third_harvest(self) -> None:
        """
        Test that lime is next due the season after this one when this
        season's crop is the last harvest of the farmland's interval.
        """
        assert (
            _spelt_53().next_due_season(4, 2, limed_this_season=False, harvest_this_season=True)
            == 5
        )
        assert (
            _sugar_beet_173().next_due_season(4, 1, limed_this_season=False, harvest_this_season=True)
            == 5
        )

    def test_a_fallow_season_pushes_the_due_season_back(self) -> None:
        """
        Test that a season with no harvest (fallow, or no crop) doesn't
        count towards the due interval, so lime is due a season later.
        """
        assert (
            _spelt_53().next_due_season(4, 2, limed_this_season=False, harvest_this_season=False)
            == 6
        )

    def test_due_this_season_once_the_interval_has_passed(self) -> None:
        """
        Test that lime is next due this season when the farmland's interval
        of harvests has already passed since it was last limed.
        """
        assert (
            _spelt_53().next_due_season(4, 3, limed_this_season=False, harvest_this_season=True)
            == 4
        )
        assert (
            _sugar_beet_173().next_due_season(4, 2, limed_this_season=False, harvest_this_season=True)
            == 4
        )

    def test_liming_this_season_restarts_the_count(self) -> None:
        """
        Test that a lime event this season restarts the count from this
        season's harvest.
        """
        assert (
            _spelt_53().next_due_season(4, 3, limed_this_season=True, harvest_this_season=True)
            == 7
        )

    def test_none_with_no_lime_record(self) -> None:
        """
        Test that there's no next due season without a lime record.
        """
        assert (
            _spelt_53().next_due_season(4, None, limed_this_season=False, harvest_this_season=True)
            is None
        )


class TestLimePlanAfterThreeHarvests:
    def test_spelt_53_lime_plan(self) -> None:
        """
        Test that farmland #53's lime plan after 3 harvests matches the
        spec's worked figures: a 0.38-0.75 pH drop, a 2,190-4,380 L/ha
        rate, and a 13,378 L field total.
        """
        plan = _spelt_53().build_plan(3, limed_this_season=False)

        assert plan.status == LimeStatus.DUE
        assert plan.ph_drop_range.min == pytest.approx(0.375)
        assert plan.ph_drop_range.max == pytest.approx(0.75)
        assert plan.rate_range == RateRange(min=2190, max=4380)
        assert plan.field_total_liters == pytest.approx(13378, rel=TOLERANCE)
        assert plan.ideal_ph_range == RateRange(min=6.0, max=6.75)

    def test_triticale_70_lime_plan(self) -> None:
        """
        Test that farmland #70's lime plan after 3 harvests matches the
        spec's worked field total of 7,555 L.
        """
        plan = _triticale_70().build_plan(3, limed_this_season=False)

        assert plan.field_total_liters == pytest.approx(7555, rel=TOLERANCE)
        assert plan.rate_range == RateRange(min=2190, max=4380)

    def test_wheat_189_lime_plan(self) -> None:
        """
        Test that farmland #189's lime plan after 3 harvests matches the
        spec's worked field total of 82,588 L, with its silty clay zone
        left out of the ideal pH range, and that its heavy-majority soil
        (62% loam/silty clay) is due after only 2 harvests.
        """
        plan = _wheat_189().build_plan(3, limed_this_season=False)

        assert plan.field_total_liters == pytest.approx(82588, rel=TOLERANCE)
        assert plan.ideal_ph_range == RateRange(min=6.5, max=6.75)
        assert _wheat_189()._status(2, limed_this_season=False) == LimeStatus.DUE

    def test_sugar_beet_173_lime_plan(self) -> None:
        """
        Test that farmland #173's lime plan after 3 harvests matches the
        spec's worked field total of 10,906 L, shown as a single rate (one
        soil type), and that its no-lime-record estimate uses its own
        (heavy) interval of 2 harvests: 2,920 L/ha, 7,270.8 L total.
        """
        plan = _sugar_beet_173().build_plan(3, limed_this_season=False)

        assert plan.field_total_liters == pytest.approx(10906, rel=TOLERANCE)
        assert plan.rate_range == RateRange(min=4380, max=4380)
        assert plan.ideal_ph_range == RateRange(min=7.0, max=7.0)

        no_record_plan = _sugar_beet_173().build_plan(None, limed_this_season=False)
        assert no_record_plan.rate_range == RateRange(min=2920, max=2920)
        assert no_record_plan.field_total_liters == pytest.approx(2920 * 2.49, rel=TOLERANCE)


class TestLimeHistory:
    def test_history_counts_harvests_since_the_last_lime_before_the_season(self) -> None:
        """
        Test that history counts harvests from the season a farmland was
        last limed in (inclusive) up to the season being planned, and
        reports that season's number.
        """
        season_farmlands = [
            _season_farmland(1, limed=True),
            _season_farmland(2),
            _season_farmland(3),
        ]

        history = LimeCalculator.history(season_farmlands, season_number=4)

        assert history == LimeHistory(harvests_since_limed=3, limed_season_number=1)

    def test_history_ignores_fallow_and_cropless_seasons_as_harvests(self) -> None:
        """
        Test that a fallow season or one with no crop assigned doesn't
        count as a harvest towards the lime interval.
        """
        season_farmlands = [
            _season_farmland(1, limed=True),
            _season_farmland(2, fallow=True),
            _season_farmland(3, crop_id=None),
        ]

        history = LimeCalculator.history(season_farmlands, season_number=4)

        assert history.harvests_since_limed == 1

    def test_history_is_none_with_no_lime_record_before_the_season(self) -> None:
        """
        Test that history reports no harvests and no limed season when
        there's no lime event before the season being planned.
        """
        season_farmlands = [_season_farmland(1), _season_farmland(2, limed=True)]

        history = LimeCalculator.history(season_farmlands, season_number=2)

        assert history == LimeHistory(harvests_since_limed=None, limed_season_number=None)
