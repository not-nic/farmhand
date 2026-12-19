"""
Seed calculator unit tests, using the #189 Wheat worked example from
Calculations.md.
"""

from dataclasses import dataclass, field

import pytest

from src.api.constants import FarmTypes, SoilTypes
from src.api.core.repositories import FarmlandRepository
from src.api.services.calculations.game_values import BASE_SEED_PRICE
from src.api.services.calculations.seeds import SeedCalculator
from src.api.services.calculations.soil_zones import RateRange
from src.api.services.calculations.yields import YieldCalculator

TOLERANCE = 0.005

WHEAT_189_FIELD_HA = 23.22
WHEAT_189_SOIL_TYPES = {
    "sandy_loam": 8.73 / WHEAT_189_FIELD_HA * 100,
    "loam": 13.55 / WHEAT_189_FIELD_HA * 100,
    "silty_clay": 0.94 / WHEAT_189_FIELD_HA * 100,
}
WHEAT_SEED_RATES = {
    "low": {
        "seeds_per_sqm": 180.0,
        "liters_per_ha": 184.8,
        "yield_factor": {"sandy_loam": 0.95, "loam": 1.0, "silty_clay": 0.777},
    },
    "medium": {
        "seeds_per_sqm": 300.0,
        "liters_per_ha": 308.0,
        "yield_factor": {"sandy_loam": 1.0, "loam": 1.0, "silty_clay": 1.0},
    },
    "high": {
        "seeds_per_sqm": 420.0,
        "liters_per_ha": 431.2,
        "yield_factor": {"sandy_loam": 1.0, "loam": 1.0, "silty_clay": 1.111},
    },
}
WHEAT_YIELD_POTENTIAL = {"sandy_loam": 1.0, "loam": 1.25, "silty_clay": 0.9}


@dataclass
class _Farm:
    """A minimal stand-in for a Farm, carrying only its farm type."""

    farm_type: FarmTypes


@dataclass
class _Crop:
    """A minimal stand-in for a Crop, carrying only its seed/yield fields."""

    seed_liters_per_ha: float
    seed_rates: dict | None = None
    yield_potential: dict | None = field(default=None)


class _Farmland:
    """A minimal stand-in for a Farmland, carrying its soil split and farm type."""

    def __init__(
        self,
        field_soil_types: dict[str, float] | None,
        field_size_ha: float,
        farm_type: FarmTypes = FarmTypes.PRECISION_FARMING,
    ) -> None:
        self.field_soil_types = field_soil_types
        self.field_size_ha = field_size_ha
        self.farm = _Farm(farm_type=farm_type)


def _wheat_189() -> SeedCalculator:
    crop = _Crop(seed_liters_per_ha=308.0, seed_rates=WHEAT_SEED_RATES)
    return SeedCalculator(crop, _Farmland(WHEAT_189_SOIL_TYPES, WHEAT_189_FIELD_HA))


class TestSeedPlanForWheat189:
    def test_build_plan_matches_the_spec_worked_example(self) -> None:
        """
        Test that farmland #189's variable-rate seed plan matches the
        spec's worked figures: 5,598 L, £7,054, shown as a 184.8-308 L/ha
        range (the 4% silty clay zone left out).
        """
        plan = _wheat_189().build_plan()

        assert plan.liters == pytest.approx(5598, rel=TOLERANCE)
        assert plan.cost == pytest.approx(7054, rel=TOLERANCE)
        assert plan.rate_range == RateRange(min=184.8, max=308.0)

    def test_build_plan_chooses_the_spec_levels_per_zone(self) -> None:
        """
        Test that each zone is sown at the level the spec's worked
        example picks: medium for sandy loam, low for loam, high for
        silty clay.
        """
        plan = _wheat_189().build_plan()
        levels = {soil.value: choice.level for soil, choice in plan.choices.items()}

        assert levels == {"sandy_loam": "medium", "loam": "low", "silty_clay": "high"}


class TestSeedLevelTieBreak:
    def test_picks_fewest_liters_when_every_level_ties(self) -> None:
        """
        Test that when every level's yield factor ties for a soil (loam,
        1.0 across low/medium/high in the Wheat rates), the level with
        the fewest litres per hectare (low) is chosen.
        """
        crop = _Crop(seed_liters_per_ha=308.0, seed_rates=WHEAT_SEED_RATES)
        calculator = SeedCalculator(crop, _Farmland({"loam": 100.0}, 10.0))

        plan = calculator.build_plan()
        choice = plan.choices[SoilTypes.LOAM]

        assert choice.level == "low"
        assert choice.liters_per_ha == 184.8
        assert choice.yield_factor == 1.0

    def test_picks_fewest_liters_when_the_top_two_levels_tie(self) -> None:
        """
        Test that when only the top two levels tie for a soil (sandy
        loam, 1.0 for medium and high in the Wheat rates), medium is
        chosen for its fewer litres, matching the spec's worked example.
        """
        crop = _Crop(seed_liters_per_ha=308.0, seed_rates=WHEAT_SEED_RATES)
        calculator = SeedCalculator(crop, _Farmland({"sandy_loam": 100.0}, 10.0))

        plan = calculator.build_plan()
        choice = plan.choices[SoilTypes.SANDY_LOAM]

        assert choice.level == "medium"
        assert choice.liters_per_ha == 308.0


class TestFlatRateFallback:
    def test_falls_back_to_flat_rate_when_the_crop_has_no_seed_rates(self) -> None:
        """
        Test that a crop with no seed rates (e.g. Spelt) uses the flat
        seed rate on a Precision Farming farm, with every zone's yield
        factor at 1.0.
        """
        field_ha = 10.0
        crop = _Crop(seed_liters_per_ha=150.0, seed_rates=None)
        calculator = SeedCalculator(crop, _Farmland({"loam": 60.0, "sandy_loam": 40.0}, field_ha))

        plan = calculator.build_plan()

        assert plan.liters == pytest.approx(field_ha * 150.0)
        assert plan.cost == pytest.approx(field_ha * 150.0 * BASE_SEED_PRICE)
        assert plan.rate_range == RateRange(min=150.0, max=150.0)
        assert all(
            choice.level is None and choice.yield_factor == 1.0 for choice in plan.choices.values()
        )

    def test_falls_back_to_flat_rate_on_a_base_game_farm_even_with_seed_rates(self) -> None:
        """
        Test that a base game farm uses the flat seed rate even when the
        crop has Precision Farming seed rates, since variable-rate
        seeding only applies to Precision Farming farms.
        """
        field_ha = 15.0
        crop = _Crop(seed_liters_per_ha=500.0, seed_rates=WHEAT_SEED_RATES)
        calculator = SeedCalculator(
            crop, _Farmland({"loam": 100.0}, field_ha, farm_type=FarmTypes.BASE)
        )

        plan = calculator.build_plan()

        assert plan.liters == pytest.approx(field_ha * 500.0)
        assert plan.rate_range == RateRange(min=500.0, max=500.0)


@pytest.mark.usefixtures("db", "unit_test_user")
class TestSeedCalculatorWithDbFixtures:
    @pytest.fixture
    def valid_crop(self, farm_crops):
        """Fixture of a normal valid crop (Wheat), with no seed rates set."""
        return next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

    def test_flat_plan_doubles_when_an_equal_sized_farmland_is_combined_in(
        self, db, farm, base_game_farmland, valid_crop
    ):
        """
        Test that combining an equal-sized farmland into a main farmland
        doubles the flat-rate seed plan's litres, since 'field_size_ha'
        is used instead of the main farmland's own 'size_ha'.

        :param db: (Session) database session fixture
        :param farm: (Farm) farm fixture
        :param base_game_farmland: (Farmland) base game farmland fixture
        :param valid_crop: (Crop) valid crop fixture
        """
        farmland_repository = FarmlandRepository(db)
        baseline = SeedCalculator(valid_crop, base_game_farmland).build_plan()

        equal_sized_member = farmland_repository.create(
            farm_id=farm.id, number=50, size_ha=base_game_farmland.size_ha, owned=True
        )
        farmland_repository.update(equal_sized_member, combined_into_id=base_game_farmland.id)
        db.refresh(base_game_farmland)

        combined = SeedCalculator(valid_crop, base_game_farmland).build_plan()

        assert combined.liters == pytest.approx(baseline.liters * 2)


class TestYieldMultiplierWithSeedFactors:
    def test_yield_multiplier_matches_the_spec_worked_example(self) -> None:
        """
        Test that farmland #189's yield multiplier rises from the plain
        soil-weighted potential (1.1418) to 1.1459 once the chosen seed
        rate levels' yield factors are applied, matching the spec's
        worked example.
        """
        crop = _Crop(
            seed_liters_per_ha=308.0,
            seed_rates=WHEAT_SEED_RATES,
            yield_potential=WHEAT_YIELD_POTENTIAL,
        )
        seed_plan = SeedCalculator(
            crop, _Farmland(WHEAT_189_SOIL_TYPES, WHEAT_189_FIELD_HA)
        ).build_plan()

        multiplier = YieldCalculator.yield_multiplier(
            crop, WHEAT_189_SOIL_TYPES, seed_plan.yield_factor_by_soil
        )

        assert multiplier == pytest.approx(1.1459, abs=0.0005)
