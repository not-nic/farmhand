"""
Module containing pydantic models for maps, as returned by the farmhand-data-api.
"""

from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from src.api.constants import FarmlandType
from src.api.core.schema.pagination import PaginationParams
from src.api.core.schema.precision_farming import SoilTypePolygons, SoilTypeValues

SQM_PER_HA = 10000

PerHectare = Annotated[float, AfterValidator(lambda value: value * SQM_PER_HA)]


class MapFarmlandModel(BaseModel):
    """
    Pydantic model representing a map's farmland retrieved from the data-api.
    """

    number: int
    price_per_ha: float | None = None
    price_scale: float | None = None
    starting: bool = Field(default=False, validation_alias="default", serialization_alias="default")
    size_ha: float | None = None
    coordinates: list | None = None
    soil_types: SoilTypeValues | None = None
    soil_zones: SoilTypePolygons | None = None
    area_types: dict[str, float] | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def type(self) -> FarmlandType:
        """
        Return the farmland's starting type: a field when it's a starting
        farmland, or at least 95% farmland.
        """
        farmland_threshold = 95
        farmland_percent = (self.area_types or {}).get("farmland", 0)
        is_field = self.starting or farmland_percent >= farmland_threshold
        return FarmlandType.FIELD if is_field else FarmlandType.OTHER


class MapSeedRateModel(BaseModel):
    """
    Pydantic model representing one Precision Farming seed rate level of a map's crop.
    yield_factor scales the crop's soil yield_potential when sown at this rate.
    """

    seeds_per_sqm: float
    liters_per_ha: PerHectare = Field(validation_alias="liters_per_sqm")
    yield_factor: SoilTypeValues | None = Field(default=None, validation_alias="yield_potential")


class MapSeedRatesModel(BaseModel):
    """
    Pydantic model representing a map crop's low, medium and high Precision Farming seed rates.
    """

    low: MapSeedRateModel
    medium: MapSeedRateModel
    high: MapSeedRateModel


class MapCropModel(BaseModel):
    """
    Pydantic model representing a map's crop retrieved from the data-api.
    """

    fruit_type: str
    name: str
    color: str | None = None
    yield_per_ha: PerHectare = Field(validation_alias="yield_liters_per_sqm")
    seed_liters_per_ha: PerHectare = Field(validation_alias="seed_liters_per_sqm")
    price_per_liter: float | None = None
    needs_rolling: bool
    root_crop: bool
    planted_in: list[str]
    harvested_in: list[str]
    nitrogen_targets: SoilTypeValues | None = None
    yield_potential: SoilTypeValues | None = None
    seed_rates: MapSeedRatesModel | None = None


class MapAssetModel(BaseModel):
    """
    Pydantic model representing a map asset (icon, overview, preview) retrieved from the data-api.
    """

    asset_type: str
    uri: str = Field(alias="asset_uri")

    model_config = ConfigDict(populate_by_name=True)


class MapModel(BaseModel):
    """
    Pydantic model representing a Farming Simulator map retrieved from the data-api.
    """

    id: int
    name: str
    category: str
    author: str
    release_date: date
    version: str
    width: int | None = None
    height: int | None = None
    assets: list[MapAssetModel] = Field(default_factory=list)
    farmlands: list[MapFarmlandModel] = Field(default_factory=list)
    crops: list[MapCropModel] = Field(default_factory=list)

    def asset_uri(self, asset_type: str) -> str | None:
        """
        Get the first asset uri matching a given asset_type (e.g. 'overview', 'icon').
        :param asset_type: the type of asset to look for.
        :return: the asset's uri, or None if no matching asset exists.
        """
        return next((asset.uri for asset in self.assets if asset.asset_type == asset_type), None)


class MapPreviewResponse(BaseModel):
    """
    Pydantic model for a Map Preview object retrieved from the data-api.
    """

    id: int
    name: str
    category: str
    author: str
    version: str
    release_date: date
    tagline: str | None = None
    width: int | None = None
    height: int | None = None
    icon_uri: str | None = None
    overview_uri: str | None = None
    farmland_count: int
    starting_farmland_count: int


class MapPreviewQuery(PaginationParams):
    """
    Pydantic model for the GET /maps query parameters, passed through to the data-api.
    """

    category: str | None = None
    search: str | None = Field(default=None, min_length=1)


class AssetResolveResponse(BaseModel):
    """
    Response model for a resolved asset: a temporary download link for an
    's3://' asset uri.
    """

    url: str
    expires_at: datetime
