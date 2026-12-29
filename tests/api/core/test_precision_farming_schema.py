"""
Precision Farming Schema Unit Tests.
"""

import pytest
from pydantic import ValidationError

from src.api.constants import SoilTypes
from src.api.core.schema.precision_farming import SeedRates, SoilTypeValues


class TestSoilTypeValues:
    def test_has_a_field_per_soil_type(self):
        """
        Test that the model's fields match the SoilTypes enum.
        """
        assert set(SoilTypeValues.model_fields) == {soil_type.value for soil_type in SoilTypes}

    def test_dump_leaves_out_missing_soil_types(self):
        """
        Test that soil types without a value aren't dumped.
        """
        assert SoilTypeValues(loam=1.25).model_dump() == {"loam": 1.25}

    def test_unknown_soil_type_raises(self):
        """
        Test that an unknown soil type key fails validation.
        """
        with pytest.raises(ValidationError):
            SoilTypeValues.model_validate({"not-a-soil": 1.0})

    def test_negative_value_raises(self):
        """
        Test that a negative soil type value fails validation.
        """
        with pytest.raises(ValidationError):
            SoilTypeValues(loam=-1.0)

    def test_scaled_multiplies_set_soil_types(self):
        """
        Test that scaling multiplies each set soil type and leaves the others unset.
        """
        assert SoilTypeValues(loam=40, silty_clay=10).scaled(0.5).model_dump() == {
            "loam": 20,
            "silty_clay": 5,
        }

    def test_minus_never_goes_below_zero(self):
        """
        Test that subtracting stops at 0 and treats a soil type missing from the other as 0.
        """
        remaining = SoilTypeValues(loam=40, silty_clay=10, sandy_loam=5).minus(
            SoilTypeValues(loam=15, silty_clay=30)
        )

        assert remaining.model_dump() == {"loam": 25, "silty_clay": 0, "sandy_loam": 5}


class TestSeedRates:
    LEVEL = {"seeds_per_sqm": 300.0, "liters_per_ha": 308.0}

    def test_dumps_nested_yield_factor(self):
        """
        Test that seed rates dump to plain dicts, with only the soil types given.
        """
        seed_rates = SeedRates(
            low={**self.LEVEL, "yield_factor": {"loam": 0.9}},
            medium=self.LEVEL,
            high=self.LEVEL,
        )

        assert seed_rates.model_dump()["low"] == {**self.LEVEL, "yield_factor": {"loam": 0.9}}
        assert seed_rates.model_dump()["medium"]["yield_factor"] is None

    def test_missing_level_raises(self):
        """
        Test that seed rates without all of low, medium and high fail validation.
        """
        with pytest.raises(ValidationError):
            SeedRates(low=self.LEVEL, medium=self.LEVEL)

    def test_extra_level_raises(self):
        """
        Test that an unexpected level fails validation.
        """
        with pytest.raises(ValidationError):
            SeedRates.model_validate(
                {"low": self.LEVEL, "medium": self.LEVEL, "high": self.LEVEL, "extreme": self.LEVEL}
            )
