"""
Python module containing Season / SeasonFarmland Request / Response Pydantic Models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.api.constants import CropStatus, FarmlandType, SeasonStatus
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.game_values import MAX_PH, MIN_PH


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


class SeasonStartRequest(BaseModel):
    """
    Request model for starting a planned season.
    """

    model_config = ConfigDict(extra="forbid")

    harvest_remaining: bool = False


class SeasonFarmlandResponse(BaseModel):
    """
    Response model for a single farmland season on a season's board.
    """

    id: UUID
    farmland_number: int
    farmland_name: str | None = None
    size_ha: float
    type: FarmlandType
    crop: str | None = None
    cover_crop: str | None = None
    fallow: bool
    notes: str | None = None
    crop_status: CropStatus
    harvested_at: datetime | None = None


class SeasonBoardResponse(SeasonResponse):
    """
    Response model for a season and its board, i.e. every farmland season for the season.
    """

    farmlands: list[SeasonFarmlandResponse]


class PhValues(SoilTypeValues):
    """
    Actual pH levels per soil type, within the game's pH range.
    """

    loamy_sand: float | None = Field(default=None, ge=MIN_PH, le=MAX_PH)
    sandy_loam: float | None = Field(default=None, ge=MIN_PH, le=MAX_PH)
    loam: float | None = Field(default=None, ge=MIN_PH, le=MAX_PH)
    silty_clay: float | None = Field(default=None, ge=MIN_PH, le=MAX_PH)


class SeasonFarmlandUpdate(BaseModel):
    """
    Request model for a partial update to a farmland season. Crops are fruit
    types within the farm, and null clears one.
    """

    crop: str | None = None
    cover_crop: str | None = None
    fallow: bool | None = None
    notes: str | None = None
    crop_status: CropStatus | None = None
    harvested_at: datetime | None = None
    ph: PhValues | None = None

    @model_validator(mode="after")
    def check_fallow_without_crop(self) -> SeasonFarmlandUpdate:
        """
        Reject an update that sets both fallow and a main crop.

        :return: (SeasonFarmlandUpdate) the validated update
        """
        if self.fallow and self.crop is not None:
            raise ValueError("A farmland can't be fallow and have a crop at the same time.")
        return self


class FarmlandHistoryEntry(BaseModel):
    """
    One entry of a farmland's crop history: a season of that farmland.
    """

    season_number: int
    season_status: SeasonStatus
    crop: str | None = None
    cover_crop: str | None = None
    fallow: bool
    harvested_at: datetime | None = None


class CropHistorySeason(BaseModel):
    """
    One entry of a farm's crop history seasons list: a season's number and status.
    """

    number: int
    status: SeasonStatus


class CropHistoryEntry(BaseModel):
    """
    One entry of a farm's crop history: a farmland season that has a
    crop assigned, used for crop rotation charts and grids.
    """

    season_number: int
    farmland_number: int
    farmland_name: str | None = None
    crop: str | None = None
    fallow: bool
    area_ha: float


class CropHistoryResponse(BaseModel):
    """
    Response model for a farm's crop rotation history across every season.
    """

    seasons: list[CropHistorySeason]
    entries: list[CropHistoryEntry]


class CropSplitEntry(BaseModel):
    """
    One slice of a season's crop split: a crop, or the fallow land, with its
    share of the planned (planted or fallow) area.
    """

    crop: str | None = None
    fallow: bool = False
    area_ha: float
    percent: float


class SeasonEstimatesTotals(BaseModel):
    """
    Totals of the per-farmland-season MetricService estimates across every farmland season in a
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
