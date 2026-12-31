"""
Python module containing the Seasons Planning table and drawer Request /
Response Pydantic Models: flags, the nitrogen and lime plans, rotation and
the per-farmland drawer.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.constants import (
    CropStatus,
    FieldEventKind,
    FlagKind,
    FlagState,
    NitrogenSource,
    NitrogenTiming,
    SeasonStatus,
    SoilTypes,
)
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues
from src.api.services.calculations.lime import LimeStatus


class NitrogenAppliedPayload(BaseModel):
    """
    The amounts a nitrogen pass spread, stored on its event under the original key names.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    pass_id: UUID = Field(alias="layer_id")
    source: NitrogenSource
    kg_per_soil: SoilTypeValues = Field(alias="kg_per_zone")
    total_kg: float


class FlagResponse(BaseModel):
    """
    Response model for one computed flag (Plow, Lime or Spray).
    """

    kind: FlagKind
    state: FlagState
    reason: str
    event_id: UUID | None = None


class NitrogenCreditsResponse(BaseModel):
    """
    Response model for a nitrogen plan's soil credits.
    """

    chopped_straw: bool
    cover_crop: str | None = None
    kg_per_ha: float


class NitrogenPassResponse(BaseModel):
    """
    Response model for one computed pass of a nitrogen plan.
    """

    id: UUID | None = None
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float
    kg_per_ha_range: Range
    liters: float
    liters_per_ha_range: Range
    cost: float
    applied: bool
    event_id: UUID | None = None
    timing: NitrogenTiming
    due_month: str | None = None
    fills_rest: bool
    kg_per_soil: SoilTypeValues
    allocated: bool


class NitrogenPlanResponse(BaseModel):
    """
    Response model for a farmland's full nitrogen plan for a season.
    """

    no_nitrogen_needed: bool
    credits: NitrogenCreditsResponse
    passes: list[NitrogenPassResponse]
    target_kg_per_ha: float
    in_place_kg_per_ha: float
    nitrogen_targets: SoilTypeValues
    planned_kg_per_ha: float
    in_place_kg_per_soil: SoilTypeValues
    organic_rate_kg_per_ha: float
    source_options: list[NitrogenSource]


class LimeZoneResponse(BaseModel):
    """
    Response model for one soil type's pH on a farmland.
    """

    soil: SoilTypes
    share: float = Field(ge=0, le=1)
    ideal_ph: float
    ph_drop_per_harvest: float
    ph: float | None = None
    estimated_ph: float


class LimePlanResponse(BaseModel):
    """
    Response model for a farmland's lime estimate for a season.
    """

    status: LimeStatus
    ph_drop_range: Range
    rate_range: Range
    field_total_l: float
    cost: float
    harvests_since_limed: int | None
    next_due_season: int | None
    last_limed_season: int | None = None
    event_id: UUID | None = None
    zones: list[LimeZoneResponse]


class RotationEntry(BaseModel):
    """
    Response model for one entry of a farmland's rotation strip.
    """

    season_number: int
    label: str
    crop: str | None = None
    fallow: bool
    current: bool


class FarmlandPlanHeader(BaseModel):
    """
    Response model for the planning drawer's header.
    """

    farmland_number: int
    farmland_name: str | None = None
    crop: str | None = None
    crop_status: CropStatus
    size_ha: float
    organic: bool
    can_record: bool


class FarmlandPlanResponse(BaseModel):
    """
    Response model for a farmland's planning drawer for a season.
    """

    header: FarmlandPlanHeader
    rotation: list[RotationEntry]
    nitrogen: NitrogenPlanResponse | None = None
    lime: LimePlanResponse | None = None
    flags: list[FlagResponse]
    notes: str | None = None


class SeasonPlanRow(BaseModel):
    """
    Response model for one row of the season planning table.
    """

    farmland_number: int
    farmland_name: str | None = None
    size_ha: float
    organic: bool
    crop: str | None = None
    crop_status: CropStatus
    fallow: bool
    cover_crop: str | None = None
    flags: list[FlagResponse]
    can_record: bool


class SeasonPlanResponse(BaseModel):
    """
    Response model for a season's planning table.
    """

    number: int
    status: SeasonStatus
    rows: list[SeasonPlanRow]


class NitrogenPassUpdate(BaseModel):
    """
    Request model for one pass of a nitrogen plan update, with no rate to use the default or finish the rest.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    source: NitrogenSource
    kg_per_ha: float | None = Field(default=None, ge=0)
    timing: NitrogenTiming = NitrogenTiming.SOWING


class NitrogenPlanUpdate(BaseModel):
    """
    Request model for updating a farmland's nitrogen plan for a season.
    """

    model_config = ConfigDict(extra="forbid")

    chopped_straw: bool | None = None
    passes: list[NitrogenPassUpdate] | None = None


class EventCreateRequest(BaseModel):
    """
    Request model for recording a field event, with a pass id or position when it's a nitrogen pass.
    """

    model_config = ConfigDict(extra="forbid")

    kind: FieldEventKind
    pass_id: UUID | None = None
    pass_number: int | None = None
