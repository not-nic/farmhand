"""
Python module containing the Seasons Planning table and drawer Request /
Response Pydantic Models: flags, the nitrogen and lime plans, rotation and
the per-farmland drawer.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.constants import CropStatus, FieldEventKind, SeasonStatus, SoilTypes
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.flags import FlagKind, FlagState
from src.api.services.calculations.game_values import LayerRole, NitrogenSource
from src.api.services.calculations.lime import LimeStatus
from src.api.services.calculations.soil_zones import RateRange


class Range(BaseModel):
    """
    A min/max range of a per-hectare or per-litre figure across a
    farmland's major soil zones.
    """

    model_config = ConfigDict(frozen=True)

    min: float
    max: float

    @classmethod
    def from_rate_range(cls, rate_range: RateRange) -> Range:
        """
        Build a range from a calculator's RateRange.

        :param rate_range: (RateRange) the computed range.
        :return: (Range) the response range.
        """
        return cls(min=rate_range.min, max=rate_range.max)


class NitrogenAppliedPayload(BaseModel):
    """
    Payload stored on a 'nitrogen_applied' event: the layer's computed
    per-zone amount at the moment it was marked applied.
    """

    model_config = ConfigDict(extra="forbid")

    layer_id: UUID
    source: NitrogenSource
    kg_per_zone: SoilTypeValues
    total_kg: float


class FlagResponse(BaseModel):
    """
    Response model for one computed flag (Plow, Lime or Spray).
    """

    kind: FlagKind
    state: FlagState
    reason: str
    event_id: UUID | None = None


class SourceOptionsResponse(BaseModel):
    """
    Response model for a nitrogen plan's available layer sources: organic
    sources for the organic layer(s), and top-up sources for the top-up
    layer, which are organic-only on an organic farmland.
    """

    organic: list[NitrogenSource]
    top_up: list[NitrogenSource]


class NitrogenCreditsResponse(BaseModel):
    """
    Response model for a nitrogen plan's soil credits.
    """

    chopped_straw: bool
    cover_crop: str | None = None
    kg_per_ha: float


class NitrogenLayerResponse(BaseModel):
    """
    Response model for one computed layer of a nitrogen plan.
    """

    id: UUID | None = None
    role: LayerRole
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float
    kg_per_ha_range: Range
    liters: float
    liters_per_ha_range: Range
    cost: float
    applied: bool
    event_id: UUID | None = None


class NitrogenPlanResponse(BaseModel):
    """
    Response model for a farmland's full nitrogen plan for a season.
    """

    no_nitrogen_needed: bool
    credits: NitrogenCreditsResponse
    layers: list[NitrogenLayerResponse]
    target_kg_per_ha: float
    in_place_kg_per_ha: float
    nitrogen_targets: SoilTypeValues
    source_options: SourceOptionsResponse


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


class NitrogenLayerUpdate(BaseModel):
    """
    Request model for one layer of a nitrogen plan update. 'id' identifies
    an existing stored layer; omit it for a new layer.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    role: LayerRole
    source: NitrogenSource
    kg_per_ha: float | None = None


class NitrogenPlanUpdate(BaseModel):
    """
    Request model for updating a farmland's nitrogen plan for a season.
    """

    model_config = ConfigDict(extra="forbid")

    chopped_straw: bool | None = None
    layers: list[NitrogenLayerUpdate]


class EventCreateRequest(BaseModel):
    """
    Request model for recording a field event against a farmland's season.
    For a 'nitrogen_applied' event, either 'layer_id' or 'pass_number'
    identifies the layer to apply; 'pass_number' is used to apply a
    default layer that hasn't been saved yet (the season farmland has no
    stored layers), by its position among the default passes.
    """

    model_config = ConfigDict(extra="forbid")

    kind: FieldEventKind
    layer_id: UUID | None = None
    pass_number: int | None = None
