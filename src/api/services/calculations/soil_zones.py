"""
Python module containing Soil Zones to split a farmland by soil type.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from src.api.constants import SoilTypes
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues

MINOR_ZONE_SHARE = 0.05
ZoneRate = Callable[["SoilZone"], float]


@dataclass(frozen=True)
class SoilZone:
    """
    One soil type's share of a farmland.
    """

    soil: SoilTypes
    share: float
    ha: float


@dataclass(frozen=True)
class RateRange:
    """
    The lowest and highest zone rate for a farmland-wide figure.
    """

    min: float
    max: float


class SoilZones:
    """
    A farmland's soil zones.
    """

    def __init__(self, zones: list[SoilZone], field_ha: float) -> None:
        self.zones = zones
        self.field_ha = field_ha

    @classmethod
    def from_field(
        cls, field_soil_types: dict[str, float] | None, field_size_ha: float
    ) -> SoilZones:
        """
        Create a farmland's soil zones from its soil types.

        :param field_soil_types: (dict[str, float] | None) the share of each soil type.
        :param field_size_ha: (float) the farmland's size in hectares.
        :return: (SoilZones) the farmland's soil zones.
        """
        zones = []
        for soil_key, percent in (field_soil_types or {}).items():
            try:
                soil = SoilTypes(soil_key)
            except ValueError:
                continue
            share = percent / 100
            zones.append(SoilZone(soil=soil, share=share, ha=share * field_size_ha))
        return cls(zones, field_size_ha)

    @staticmethod
    def soil_rate(values: SoilTypeValues) -> ZoneRate:
        """
        Build a zone rate function from a value per soil type.

        :param values: (SoilTypeValues) a value for each soil type.
        :return: (ZoneRate) a function returning a zone's rate.
        """
        return lambda zone: getattr(values, zone.soil.value) or 0.0

    @staticmethod
    def mapping_rate(values: Mapping[SoilTypes, float]) -> ZoneRate:
        """
        Build a zone rate function from a mapping of soil type values.

        :param values: (Mapping[SoilTypes, float]) a value for each soil type.
        :return: (ZoneRate) a function returning a zone's rate.
        """
        return lambda zone: values.get(zone.soil, 0.0)

    def total(self, rate: ZoneRate) -> float:
        """
        Total a zone rate across the farmland.

        :param rate: (ZoneRate) the rate to total.
        :return: (float) the farmland total.
        """
        return sum(zone.ha * rate(zone) for zone in self.zones)

    def main_rate(self, rate: ZoneRate) -> float:
        """
        Get the rate of the soil type covering the most of the farmland.

        :param rate: (ZoneRate) the rate to look up.
        :return: (float) the main soil type's rate, or 0 if the farmland has no soil zones.
        """
        if not self.zones:
            return 0.0
        return rate(max(self.zones, key=lambda zone: zone.share))

    def range_of(self, rate: ZoneRate) -> RateRange:
        """
        Get the lowest and highest zone rate.

        :param rate: (ZoneRate) the rate to range over.
        :return: (RateRange) the rate range.
        """
        major_zones = [zone for zone in self.zones if zone.share >= MINOR_ZONE_SHARE]
        zones = major_zones or self.zones
        values = [rate(zone) for zone in zones]
        if not values:
            return RateRange(min=0.0, max=0.0)
        return RateRange(min=min(values), max=max(values))
