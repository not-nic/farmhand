"""
Python module containing unit tests for the flag service.
"""

import pytest

from src.api.constants import FieldEventKind, FlagKind, FlagState, NitrogenSource
from src.api.core.db.models import Farmland, NitrogenPass, SeasonFarmland
from src.api.core.repositories import SeasonFarmlandEventRepository
from src.api.services.planning import FlagService, LimePlanService, NitrogenPlanService


@pytest.mark.usefixtures("db", "unit_test_user")
class TestFlagService:
    @pytest.mark.parametrize(
        "season_index, recorded_events, kind, expected_state",
        [
            (1, [], FlagKind.PLOW, FlagState.REQUIRED),
            (3, [], FlagKind.PLOW, FlagState.NOT_REQUIRED),
            (1, [FieldEventKind.PLOWED], FlagKind.PLOW, FlagState.DONE),
            (0, [], FlagKind.SOW, FlagState.REQUIRED),
            (0, [FieldEventKind.SOWN], FlagKind.SOW, FlagState.DONE),
            (2, [], FlagKind.ROLL, FlagState.REQUIRED),
            (3, [], FlagKind.ROLL, FlagState.NOT_REQUIRED),
            (2, [FieldEventKind.ROLLED], FlagKind.ROLL, FlagState.DONE),
            (3, [], FlagKind.LIME, FlagState.REQUIRED),
            (1, [], FlagKind.LIME, FlagState.NOT_REQUIRED),
            (3, [FieldEventKind.LIMED], FlagKind.LIME, FlagState.DONE),
            (0, [], FlagKind.SPRAY, FlagState.REQUIRED),
            (0, [FieldEventKind.PLOWED], FlagKind.SPRAY, FlagState.NOT_REQUIRED),
            (0, [FieldEventKind.SPRAYED], FlagKind.SPRAY, FlagState.DONE),
        ],
    )
    async def test_get_flags_state_for_recorded_events(
        self,
        db,
        cropped_seasons: list[SeasonFarmland],
        season_index: int,
        recorded_events: list[FieldEventKind],
        kind: FlagKind,
        expected_state: FlagState,
    ) -> None:
        """
        Test that a flag's state follows the season's crop, lime plan and recorded events.

        :param db: (AsyncSession) database session fixture
        :param cropped_seasons: (list[SeasonFarmland]) four seasons, limed in season 1
        :param season_index: (int) index of the season to get flags for
        :param recorded_events: (list[FieldEventKind]) events recorded for the season
        :param kind: (FlagKind) the flag being checked
        :param expected_state: (FlagState) the expected flag state
        """
        season = cropped_seasons[season_index]
        events = SeasonFarmlandEventRepository(db)
        for event_kind in recorded_events:
            await events.create_event(season.id, event_kind)
        await events.save()
        await events.refresh(season, ["events"])

        flags = FlagService(LimePlanService(), NitrogenPlanService.from_db(db)).get_flags(season)

        assert next(flag for flag in flags if flag.kind == kind).state == expected_state

    @pytest.mark.parametrize(
        "recorded_events, expected_state",
        [
            ([], FlagState.REQUIRED),
            ([FieldEventKind.PLOWED], FlagState.NOT_REQUIRED),
            ([FieldEventKind.WEEDED], FlagState.DONE),
            ([FieldEventKind.SPRAYED], FlagState.DONE),
        ],
    )
    async def test_get_flags_weed_state_on_an_organic_farmland(
        self,
        db,
        organic_farmland,
        cropped_seasons: list[SeasonFarmland],
        recorded_events: list[FieldEventKind],
        expected_state: FlagState,
    ) -> None:
        """
        Test that an organic farmland shows a weed flag instead of a spray flag.

        :param db: (AsyncSession) database session fixture
        :param organic_farmland: (Farmland) the precision farming farmland, marked organic
        :param cropped_seasons: (list[SeasonFarmland]) four seasons on the farmland
        :param recorded_events: (list[FieldEventKind]) events recorded for the season
        :param expected_state: (FlagState) the expected weed flag state
        """
        season = cropped_seasons[0]
        events = SeasonFarmlandEventRepository(db)
        for event_kind in recorded_events:
            await events.create_event(season.id, event_kind)
        await events.save()
        await events.refresh(season, ["events"])

        flags = FlagService(LimePlanService(), NitrogenPlanService.from_db(db)).get_flags(season)

        assert FlagKind.SPRAY not in {flag.kind for flag in flags}
        assert next(flag for flag in flags if flag.kind == FlagKind.WEED).state == expected_state

    @pytest.mark.parametrize(
        "applied_passes, kind, expected_state",
        [
            ([], FlagKind.ORGANIC_FERTILISER, FlagState.REQUIRED),
            ([1], FlagKind.ORGANIC_FERTILISER, FlagState.DONE),
            ([], FlagKind.MINERAL_FERTILISER, FlagState.REQUIRED),
            ([1], FlagKind.MINERAL_FERTILISER, FlagState.REQUIRED),
            ([1, 2], FlagKind.MINERAL_FERTILISER, FlagState.DONE),
        ],
    )
    async def test_get_flags_fertiliser_state_for_spread_passes(
        self,
        db,
        cropped_seasons: list[SeasonFarmland],
        applied_passes: list[int],
        kind: FlagKind,
        expected_state: FlagState,
    ) -> None:
        """
        Test that each fertiliser flag is done once its planned passes are spread.

        :param db: (AsyncSession) database session fixture
        :param cropped_seasons: (list[SeasonFarmland]) four seasons on a precision farming farmland
        :param applied_passes: (list[int]) positions of the slurry then solid fertiliser passes to apply
        :param kind: (FlagKind) the fertiliser flag being checked
        :param expected_state: (FlagState) the expected flag state
        """
        season = cropped_seasons[0]
        nitrogen = NitrogenPlanService.from_db(db)
        await nitrogen.passes.bulk_create(
            season.id,
            [
                NitrogenPass(pass_number=1, source=NitrogenSource.SLURRY),
                NitrogenPass(pass_number=2, source=NitrogenSource.SOLID_FERTILIZER),
            ],
        )
        await nitrogen.events.refresh(season, ["passes"])
        for pass_number in applied_passes:
            await nitrogen.apply_pass(season, None, pass_number)
            await nitrogen.events.save()
            await nitrogen.events.refresh(season, ["events", "passes"])

        flags = FlagService(LimePlanService(), nitrogen).get_flags(season)

        assert next(flag for flag in flags if flag.kind == kind).state == expected_state

    @pytest.mark.parametrize(
        "rates, expected_state",
        [([], FlagState.REQUIRED), ([60], FlagState.REQUIRED), ([None], FlagState.DONE)],
        ids=["no passes", "spread but short", "spread to target"],
    )
    async def test_get_flags_requires_organic_fertiliser_until_an_organic_farmland_meets_its_target(
        self,
        db,
        organic_farmland: Farmland,
        cropped_seasons: list[SeasonFarmland],
        rates: list[int | None],
        expected_state: FlagState,
    ) -> None:
        """
        Test that the organic fertiliser flag is required when an organic farmland is short of nitrogen.

        :param db: (AsyncSession) database session fixture
        :param organic_farmland: (Farmland) the precision farming farmland, marked organic
        :param cropped_seasons: (list[SeasonFarmland]) four seasons on the farmland
        :param rates: (list[int | None]) the rate of each spread manure pass, None to fill the rest
        :param expected_state: (FlagState) the expected flag state
        """
        season = cropped_seasons[0]
        nitrogen = NitrogenPlanService.from_db(db)
        await nitrogen.passes.bulk_create(
            season.id,
            [
                NitrogenPass(pass_number=number, source=NitrogenSource.MANURE, kg_per_ha=rate)
                for number, rate in enumerate(rates, start=1)
            ],
        )
        await nitrogen.events.refresh(season, ["passes"])
        for nitrogen_pass in season.passes:
            await nitrogen.apply_pass(season, nitrogen_pass.id, None)
        await nitrogen.events.save()
        await nitrogen.events.refresh(season, ["events", "passes"])

        flags = FlagService(LimePlanService(), nitrogen).get_flags(season)

        organic_flag = next(flag for flag in flags if flag.kind == FlagKind.ORGANIC_FERTILISER)
        assert organic_flag.state == expected_state

    async def test_get_flags_omits_lime_and_fertiliser_on_a_base_game_farm(
        self, db, limed_season_farmlands: list[SeasonFarmland]
    ) -> None:
        """
        Test that there are no lime or fertiliser flags on a base game farm.

        :param db: (AsyncSession) database session fixture
        :param limed_season_farmlands: (list[SeasonFarmland]) four seasons on a base game farmland
        """
        flags = FlagService(LimePlanService(), NitrogenPlanService.from_db(db)).get_flags(
            limed_season_farmlands[1]
        )

        assert {flag.kind for flag in flags}.isdisjoint(
            {FlagKind.LIME, FlagKind.ORGANIC_FERTILISER, FlagKind.MINERAL_FERTILISER}
        )
