"""
Python module containing a farmland's soil composition, the share of each soil type on its field.
"""

from pydantic import Field

from src.api.constants import SoilTypes
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues

MINOR_SOIL_PERCENT = 5.0
HEAVY_SOIL_TYPES = (SoilTypes.LOAM, SoilTypes.SILTY_CLAY)
HEAVY_SOIL_PERCENT = 50.0


class SoilComposition(SoilTypeValues):
    """
    The percentage (0 to 100) of a field covered by each soil type, and the field's size.
    """

    field_size_ha: float = Field(exclude=True)

    @property
    def main(self) -> SoilTypes | None:
        """
        :return: (SoilTypes | None) the soil type covering the most of the field, None with no soil data.
        """
        return max(self.types, key=self.get, default=None)

    @property
    def types(self) -> list[SoilTypes]:
        """
        :return: (list[SoilTypes]) the soil types with a percentage, in SoilTypes order.
        """
        return [soil for soil in SoilTypes if getattr(self, soil.value) is not None]

    @property
    def is_heavy(self) -> bool:
        """
        :return: (bool) if heavy soil types cover at least half of the field.
        """
        return sum(self.get(soil) for soil in HEAVY_SOIL_TYPES) >= HEAVY_SOIL_PERCENT

    def total(self, per_ha: SoilTypeValues) -> float:
        """
        Total a per hectare value across the field.

        :param per_ha: (SoilTypeValues) the value per hectare of each soil type.
        :return: (float) the value for the whole field.
        """
        return sum(
            self.get(soil) / 100 * self.field_size_ha * per_ha.get(soil) for soil in self.types
        )

    def average(self, values: SoilTypeValues) -> float | None:
        """
        Average a value across the field's soil types, weighted by their percentage.

        :param values: (SoilTypeValues) the value of each soil type.
        :return: (float | None) the weighted average, None if no soil type on the field has a value.
        """
        soils = [
            soil
            for soil in self.types
            if self.get(soil) > 0 and getattr(values, soil.value) is not None
        ]
        if not soils:
            return None
        weights = sum(self.get(soil) for soil in soils)
        return sum(self.get(soil) * values.get(soil) for soil in soils) / weights

    def min_max(self, values: SoilTypeValues) -> Range:
        """
        Get the lowest and highest value across the field's soil types, ignoring minor soils unless they are all minor.

        :param values: (SoilTypeValues) the value of each soil type.
        :return: (Range) the lowest and highest value, 0 to 0 with no soil data.
        """
        major = [soil for soil in self.types if self.get(soil) >= MINOR_SOIL_PERCENT]
        rates = [values.get(soil) for soil in major or self.types]
        return Range(min=min(rates, default=0.0), max=max(rates, default=0.0))
