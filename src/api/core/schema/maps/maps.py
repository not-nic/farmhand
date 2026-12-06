"""
Module containing pydantic models for maps, as returned by the farmhand-data-api.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class MapFarmlandModel(BaseModel):
    """
    Pydantic model for a single farmland on a map, as returned by the data-api.
    These get snapshotted into a Farmland for each farm created on this map.
    """

    number: int
    price_per_ha: float | None = None
    price_scale: float | None = None
    default: bool = False
    size_ha: float | None = None
    coordinates: list | None = None
    soil_types: dict[str, float] | None = None
    area_types: dict[str, float] | None = None


class MapAssetModel(BaseModel):
    """
    Pydantic model for a map asset (icon, overview, preview), as returned by the data-api.
    """

    asset_type: str
    uri: str = Field(alias="asset_uri")

    model_config = ConfigDict(populate_by_name=True)


class MapModel(BaseModel):
    """
    Pydantic model for a Farming Simulator Map, as returned by the data-api.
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

    def asset_uri(self, asset_type: str) -> str | None:
        """
        Get the first asset uri matching a given asset_type (e.g. 'overview', 'icon').
        :param asset_type: the type of asset to look for.
        :return: the asset's uri, or None if no matching asset exists.
        """
        return next((asset.uri for asset in self.assets if asset.asset_type == asset_type), None)
