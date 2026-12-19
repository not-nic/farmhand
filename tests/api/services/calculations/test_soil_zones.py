"""
Python module containing unit tests for the soil zones calculator.
"""

import pytest

from src.api.constants import SoilTypes
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.soil_zones import RateRange, SoilZones


@pytest.mark.usefixtures("db", "unit_test_user")
class TestSoilZones:
    def test_from_field_builds_a_zone_per_known_soil_type(self, precision_farming_farmland) -> None:
        """
        Test that from_field builds one zone per known soil type key, and ignores an unrecognised one.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        """
        known = SoilZones.from_field(
            precision_farming_farmland.field_soil_types, precision_farming_farmland.field_size_ha
        )
        with_unknown_key = SoilZones.from_field({"loam": 60.0, "not-a-soil": 40.0}, 10.0)

        assert [zone.soil for zone in known.zones] == [SoilTypes.SANDY_LOAM]
        assert [zone.soil for zone in with_unknown_key.zones] == [SoilTypes.LOAM]

    def test_total_and_average_use_each_zones_hectares(
        self, precision_farming_farmland, wheat
    ) -> None:
        """
        Test the total and average rate across a farmland's zones.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        rate = SoilZones.soil_rate(SoilTypeValues(**wheat.nitrogen_targets))
        zones = SoilZones.from_field(
            precision_farming_farmland.field_soil_types, precision_farming_farmland.field_size_ha
        )

        assert zones.total(rate) == 15.0 * wheat.nitrogen_targets["sandy_loam"]
        assert zones.average(rate) == wheat.nitrogen_targets["sandy_loam"]

    def test_range_of_excludes_minor_zones(self, mixed_soil_farmland, wheat) -> None:
        """
        Test that the rate range leaves out a minor zone.

        :param mixed_soil_farmland: (Farmland) a farmland with a minor soil zone
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        rate = SoilZones.soil_rate(SoilTypeValues(**wheat.nitrogen_targets))
        zones = SoilZones.from_field(
            mixed_soil_farmland.field_soil_types, mixed_soil_farmland.field_size_ha
        )

        assert zones.range_of(rate) == RateRange(
            min=wheat.nitrogen_targets["loamy_sand"], max=wheat.nitrogen_targets["loam"]
        )

    @pytest.mark.parametrize("field_soil_types", [{}, None])
    def test_from_field_with_no_soil_data_has_no_zones(self, field_soil_types) -> None:
        """
        Test that an empty or missing soil type distribution produces no zones.

        :param field_soil_types: (dict | None) the soil type distribution to build from
        """
        assert SoilZones.from_field(field_soil_types, 10.0).zones == []
