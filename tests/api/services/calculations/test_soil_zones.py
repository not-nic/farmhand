"""
Soil zones unit tests, using the farmland soil splits from Calculations.md.
"""

import pytest

from src.api.constants import SoilTypes
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.soil_zones import RateRange, SoilZone, SoilZones

SPELT_53_FIELD_HA = 4.44
SPELT_53_SOIL_TYPES = {
    "loamy_sand": 2.73 / SPELT_53_FIELD_HA * 100,
    "sandy_loam": 0.04 / SPELT_53_FIELD_HA * 100,
    "loam": 1.67 / SPELT_53_FIELD_HA * 100,
}
SPELT_53_TARGETS = SoilTypeValues(loamy_sand=80, sandy_loam=100, loam=140)

WHEAT_189_FIELD_HA = 23.22
WHEAT_189_SOIL_TYPES = {
    "sandy_loam": 8.73 / WHEAT_189_FIELD_HA * 100,
    "loam": 13.55 / WHEAT_189_FIELD_HA * 100,
    "silty_clay": 0.94 / WHEAT_189_FIELD_HA * 100,
}
WHEAT_189_TARGETS = SoilTypeValues(sandy_loam=180, loam=200, silty_clay=160)


class TestSoilZonesFromField:
    def test_from_field_builds_one_zone_per_soil_type(self) -> None:
        """
        Test that each soil type key in field_soil_types becomes its own
        zone, with ha computed from its share of the farmland.
        """
        zones = SoilZones.from_field(SPELT_53_SOIL_TYPES, SPELT_53_FIELD_HA)

        loamy_sand = next(zone for zone in zones.zones if zone.soil == SoilTypes.LOAMY_SAND)
        assert loamy_sand.ha == pytest.approx(2.73, rel=1e-3)
        assert len(zones.zones) == 3

    def test_from_field_ignores_unknown_soil_keys(self) -> None:
        """
        Test that an unrecognised soil type key is left out of the zones,
        but known keys are still included.
        """
        zones = SoilZones.from_field({"loam": 60.0, "not-a-soil": 40.0}, 10.0)

        assert len(zones.zones) == 1
        assert zones.zones[0].soil == SoilTypes.LOAM

    @pytest.mark.parametrize("field_soil_types", [{}, None])
    def test_from_field_with_no_soil_data_has_no_zones(self, field_soil_types) -> None:
        """
        Test that an empty or missing soil type distribution produces no zones.

        :param field_soil_types: (dict | None) the soil type distribution to build from
        """
        zones = SoilZones.from_field(field_soil_types, 10.0)
        assert zones.zones == []


class TestSoilZonesTotals:
    def test_total_sums_zone_ha_times_rate(self) -> None:
        """
        Test that the nitrogen target total for farmland #53 matches the
        spec's worked figure of 456 kg.
        """
        zones = SoilZones.from_field(SPELT_53_SOIL_TYPES, SPELT_53_FIELD_HA)
        total = zones.total(SoilZones.soil_rate(SPELT_53_TARGETS))

        assert total == pytest.approx(456, rel=0.005)

    def test_average_divides_total_by_field_ha(self) -> None:
        """
        Test that the average rate is the total divided by the farmland's
        hectares.
        """
        zones = SoilZones.from_field(SPELT_53_SOIL_TYPES, SPELT_53_FIELD_HA)
        rate = SoilZones.soil_rate(SPELT_53_TARGETS)

        assert zones.average(rate) == pytest.approx(zones.total(rate) / SPELT_53_FIELD_HA)

    def test_average_with_no_field_ha_is_zero(self) -> None:
        """
        Test that averaging over a farmland with no hectares returns 0
        rather than dividing by zero.
        """
        zones = SoilZones([SoilZone(soil=SoilTypes.LOAM, share=1.0, ha=0.0)], field_ha=0.0)
        assert zones.average(SoilZones.soil_rate(SPELT_53_TARGETS)) == 0.0


class TestSoilZonesRange:
    def test_range_of_excludes_minor_zones(self) -> None:
        """
        Test that farmland #53's sandy loam zone (under 5% share) is left
        out of the displayed target range, matching the spec's "80-140 kg/ha".
        """
        zones = SoilZones.from_field(SPELT_53_SOIL_TYPES, SPELT_53_FIELD_HA)
        target_range = zones.range_of(SoilZones.soil_rate(SPELT_53_TARGETS))

        assert target_range == RateRange(min=80, max=140)

    def test_range_of_excludes_minor_zones_for_wheat_189(self) -> None:
        """
        Test that farmland #189's silty clay zone (just under 5% share) is
        left out of its displayed target range, matching "180-200 kg/ha".
        """
        zones = SoilZones.from_field(WHEAT_189_SOIL_TYPES, WHEAT_189_FIELD_HA)
        target_range = zones.range_of(SoilZones.soil_rate(WHEAT_189_TARGETS))

        assert target_range == RateRange(min=180, max=200)

    def test_range_of_falls_back_to_all_zones_when_every_zone_is_minor(self) -> None:
        """
        Test that when every zone would be excluded (all under 5% share),
        the range falls back to including every zone instead of being empty.
        """
        zones = SoilZones(
            [
                SoilZone(soil=SoilTypes.LOAM, share=0.02, ha=0.2),
                SoilZone(soil=SoilTypes.SANDY_LOAM, share=0.03, ha=0.3),
            ],
            field_ha=10.0,
        )
        rates = SoilTypeValues(loam=140, sandy_loam=180)

        assert zones.range_of(SoilZones.soil_rate(rates)) == RateRange(min=140, max=180)

    def test_range_of_with_a_single_uniform_rate_has_equal_min_and_max(self) -> None:
        """
        Test that a farmland with a single soil type shows one value, i.e.
        a range whose min equals its max, as for Sugar Beet #173.
        """
        zones = SoilZones.from_field({"silty_clay": 100.0}, 2.49)
        target_range = zones.range_of(SoilZones.soil_rate(SoilTypeValues(silty_clay=160)))

        assert target_range == RateRange(min=160, max=160)


class TestSoilZonesMappingRate:
    def test_mapping_rate_reads_values_by_zone_soil_type(self) -> None:
        """
        Test that a mapping-based rate looks up each zone's rate by soil
        type, defaulting to 0 for a soil type not present in the mapping.
        """
        zones = SoilZones.from_field(SPELT_53_SOIL_TYPES, SPELT_53_FIELD_HA)
        rate = SoilZones.mapping_rate({SoilTypes.LOAMY_SAND: 40.0})

        loamy_sand = next(zone for zone in zones.zones if zone.soil == SoilTypes.LOAMY_SAND)
        loam = next(zone for zone in zones.zones if zone.soil == SoilTypes.LOAM)

        assert rate(loamy_sand) == 40.0
        assert rate(loam) == 0.0
