"""
Python module containing Farm Request / Response Pydantic Models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.constants import Difficulty, FarmTypes


class FarmRequest(BaseModel):
    """
    Request model to create a farm with a custom map.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    map_id: int
    farm_type: FarmTypes = Field(default=FarmTypes.BASE)
    difficulty: Difficulty = Field(default=Difficulty.MEDIUM)


class FarmUpdate(BaseModel):
    """
    Request model for updating a farm.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    difficulty: Difficulty | None = None


class FarmResponse(BaseModel):
    """
    Response model for returning a singular farm.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    farm_type: FarmTypes
    map_name: str
    map_id: int | None
    map_category: str | None = None
    map_width: int | None = None
    map_height: int | None = None
    map_overview_uri: str | None = None
    map_icon_uri: str | None = None
    description: str
    created_at: datetime
    difficulty: Difficulty


class FarmsResponse(BaseModel):
    """
    Response model for returning a list of farms.
    """

    farms: list[FarmResponse]
    count: int


class FarmMetricsResponse(BaseModel):
    """
    Response model for a farm's farm-wide metrics.
    """

    owned_area_ha: float
    owned_farmland_count: int
    total_farmland_count: int
    farmable_farmland_count: int
    active_season_number: int | None = None
