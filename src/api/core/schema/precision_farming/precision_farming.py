"""
Pydantic models for Precision Farming crop data, shared by map and farm crops.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer

from src.api.constants import SoilTypes


class SoilTypeValues(BaseModel):
    """
    A value per soil type, one field per SoilTypes member. Soil types without a
    value are left out when dumped.
    """

    model_config = ConfigDict(extra="forbid")

    loamy_sand: float | None = Field(default=None, ge=0)
    sandy_loam: float | None = Field(default=None, ge=0)
    loam: float | None = Field(default=None, ge=0)
    silty_clay: float | None = Field(default=None, ge=0)

    @model_serializer(mode="wrap")
    def _drop_missing(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """
        Leave out soil types with no value when dumping.

        :param handler: (SerializerFunctionWrapHandler) the default serializer.
        :return: (dict[str, Any]) the soil types that have a value.
        """
        return {soil: value for soil, value in handler(self).items() if value is not None}

    def get(self, soil_type: SoilTypes | None, default: float = 0.0) -> float:
        """
        Get the value for a soil type.

        :param soil_type: (SoilTypes | None) the soil type to look up.
        :param default: (float) the value to return when the soil type is None or has no value.
        :return: (float) the soil type's value, or the default.
        """
        value = getattr(self, soil_type.value) if soil_type else None
        return default if value is None else value

    def scaled(self, factor: float) -> SoilTypeValues:
        """
        Multiply every soil type's value by a factor, leaving unset soil types unset.

        :param factor: (float) the factor to multiply by.
        :return: (SoilTypeValues) the scaled values.
        """
        return SoilTypeValues(
            **{
                soil.value: None
                if getattr(self, soil.value) is None
                else getattr(self, soil.value) * factor
                for soil in SoilTypes
            }
        )

    def minus(self, other: SoilTypeValues) -> SoilTypeValues:
        """
        Subtract another set of values from this one, never going below 0 and leaving unset soil types unset.

        :param other: (SoilTypeValues) the values to subtract, unset soil types count as 0.
        :return: (SoilTypeValues) the remaining values.
        """
        return SoilTypeValues(
            **{
                soil.value: None
                if getattr(self, soil.value) is None
                else max(0.0, getattr(self, soil.value) - other.get(soil))
                for soil in SoilTypes
            }
        )


class Range(BaseModel):
    """
    The lowest and highest value across a farmland's soil types.
    """

    model_config = ConfigDict(frozen=True)

    min: float
    max: float


Polygon = list[list[float]]


class SoilTypePolygons(BaseModel):
    """
    A list of polygons per soil type, one field per SoilTypes member, in map coordinates. Soil types without polygons are left out when dumped.
    """

    model_config = ConfigDict(extra="forbid")

    loamy_sand: list[Polygon] | None = None
    sandy_loam: list[Polygon] | None = None
    loam: list[Polygon] | None = None
    silty_clay: list[Polygon] | None = None

    @model_serializer(mode="wrap")
    def _drop_missing(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """
        Leave out soil types with no polygons when dumping.

        :param handler: (SerializerFunctionWrapHandler) the default serializer.
        :return: (dict[str, Any]) the soil types that have polygons.
        """
        return {soil: value for soil, value in handler(self).items() if value is not None}


class SeedRate(BaseModel):
    """
    One Precision Farming seed rate level. yield_factor scales the crop's soil
    yield_potential when sown at this rate.
    """

    model_config = ConfigDict(extra="forbid")

    seeds_per_sqm: float = Field(ge=0)
    liters_per_ha: float = Field(ge=0)
    yield_factor: SoilTypeValues | None = None


class SeedRates(BaseModel):
    """
    A crop's low, medium and high Precision Farming seed rates.
    """

    model_config = ConfigDict(extra="forbid")

    low: SeedRate
    medium: SeedRate
    high: SeedRate
