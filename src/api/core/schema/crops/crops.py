"""
Python module containing Crop Request / Response Pydantic Models.
"""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from src.api.constants import CropOrigin
from src.api.core.schema.maps.maps import MapCropModel
from src.api.core.schema.precision_farming import SeedRates, SoilTypeValues
from src.api.core.schema.validators import Validators

HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
CropName = Annotated[str, StringConstraints(min_length=1, max_length=255, strip_whitespace=True)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
MonthList = Annotated[
    list[str], Field(min_length=1), AfterValidator(Validators.validate_month_names)
]


class CropResponse(BaseModel):
    """
    Response model for a single crop.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    fruit_type: str
    name: str
    origin: CropOrigin
    color: str | None = None

    yield_per_ha: float
    seed_liters_per_ha: float
    price_per_liter: float | None = None
    sell_price_per_liter: float | None = None
    nitrogen_per_kg_ha: float | None = None
    nitrogen_targets: SoilTypeValues | None = None
    yield_potential: SoilTypeValues | None = None
    seed_rates: SeedRates | None = None
    root_crop: bool
    needs_rolling: bool
    cover_crop: bool
    hidden: bool
    planted_in: list[str]
    harvested_in: list[str]


class CropsResponse(BaseModel):
    """
    Response model for returning all of a farm's crops.
    """

    crops: list[CropResponse]
    count: int


class CropCreateRequest(BaseModel):
    """
    Request model to create a farm's custom crop.
    """

    model_config = ConfigDict(extra="forbid")

    name: CropName
    color: HexColor | None = None

    yield_per_ha: NonNegativeFloat
    seed_liters_per_ha: NonNegativeFloat
    price_per_liter: NonNegativeFloat | None = None
    nitrogen_per_kg_ha: NonNegativeFloat | None = None
    nitrogen_targets: SoilTypeValues | None = None
    yield_potential: SoilTypeValues | None = None
    seed_rates: SeedRates | None = None
    root_crop: bool = False
    needs_rolling: bool = False
    cover_crop: bool = False
    planted_in: MonthList
    harvested_in: MonthList


class CropUpdate(BaseModel):
    """
    Request model to partially update a crop's values.
    """

    model_config = ConfigDict(extra="forbid")

    name: CropName | None = None
    color: HexColor | None = None

    yield_per_ha: NonNegativeFloat | None = None
    seed_liters_per_ha: NonNegativeFloat | None = None
    price_per_liter: NonNegativeFloat | None = None
    nitrogen_per_kg_ha: NonNegativeFloat | None = None
    nitrogen_targets: SoilTypeValues | None = None
    yield_potential: SoilTypeValues | None = None
    seed_rates: SeedRates | None = None
    root_crop: bool | None = None
    needs_rolling: bool | None = None
    cover_crop: bool | None = None
    hidden: bool | None = None
    planted_in: MonthList | None = None
    harvested_in: MonthList | None = None


class DefaultCropModel(MapCropModel):
    """
    Pydantic model representing a default crop retrieved from the data-api.
    """

    default_crop: bool = Field(exclude=True)
