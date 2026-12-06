"""
Python module containing Season / SeasonFarmland Request / Response Pydantic Models.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from src.api.constants import SeasonStatus


class SeasonResponse(BaseModel):
    """
    Response model for returning a singular season.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    number: int
    status: SeasonStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    notes: str | None = None
    created_at: datetime


class SeasonsResponse(BaseModel):
    """
    Response model for returning a list of seasons.
    """

    seasons: list[SeasonResponse]
    count: int


class SeasonFarmlandCardResponse(BaseModel):
    """
    Response model for a single season farmland 'card' on a season's board.
    """

    id: UUID
    farmland_number: int
    farmland_name: str | None = None
    size_ha: Decimal | None = None
    is_farmable: bool
    crop: str | None = None
    cover_crop: str | None = None
    limed: bool
    slurry: bool
    manure: bool
    plowed: bool
    needs_plowing: bool
    notes: str | None = None
    harvested_at: datetime | None = None


class SeasonBoardResponse(SeasonResponse):
    """
    Response model for a season and its board, i.e. every card for the season.
    """

    cards: list[SeasonFarmlandCardResponse]


class SeasonFarmlandUpdate(BaseModel):
    """
    Request model for updating a season farmland 'card'. crop is a crop type
    string (validated against the crops table), where 'null' clears it.
    """

    crop: str | None = None
    cover_crop: str | None = None
    limed: bool | None = None
    slurry: bool | None = None
    manure: bool | None = None
    plowed: bool | None = None
    needs_plowing: bool | None = None
    notes: str | None = None
    harvested_at: datetime | None = None


class FarmlandHistoryEntry(BaseModel):
    """
    One entry of a farmland's crop history: a season's card for that farmland.
    """

    season_number: int
    season_status: SeasonStatus
    crop: str | None = None
    cover_crop: str | None = None
    harvested_at: datetime | None = None


class CropHistorySeason(BaseModel):
    """
    One entry of a farm's crop history seasons list: a season's number and status.
    """

    number: int
    status: SeasonStatus


class CropHistoryEntry(BaseModel):
    """
    One entry of a farm's crop history: a season farmland card that has a
    crop assigned, used for crop rotation charts and grids.
    """

    season_number: int
    farmland_number: int
    farmland_name: str | None = None
    crop: str
    area_ha: float


class CropHistoryResponse(BaseModel):
    """
    Response model for a farm's crop rotation history across every season.
    """

    seasons: list[CropHistorySeason]
    entries: list[CropHistoryEntry]


class CropSplitEntry(BaseModel):
    """
    One entry of a season's crop split: the area and share of the season's
    farmed area taken up by a single crop.
    """

    crop: str
    area_ha: float
    percent: float


class SeasonEstimatesTotals(BaseModel):
    """
    Totals of the per-card MetricService estimates across every card in a
    season that has a crop assigned.
    """

    potential_yield: float
    harvest_value: float
    seed_usage: float
    seed_costs: float
    fertilizer_usage: float
    fertilizer_costs: float
    harvest_income: float


class SeasonMetricsResponse(BaseModel):
    """
    Response model for a season's metrics: total/farmed area, crop split
    and estimate totals.
    """

    total_area_ha: float
    farmed_area_ha: float
    crop_split: list[CropSplitEntry]
    estimates: SeasonEstimatesTotals
