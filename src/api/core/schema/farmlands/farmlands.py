"""
Python module containing Farmland Request / Response Pydantic Models.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, PrivateAttr, computed_field

from src.api.constants import FertilizerStates, WeedStates
from src.api.core.schema.precision_farming import SoilTypeValues

# Minimum percentage of a farmland's area that must be classified as
# "farmland" for it to be considered farmable. Mirrors the map-viewer's rule.
FARMLAND_THRESHOLD = 95


class PrecisionFarmlandStateModel(BaseModel):
    """
    Pydantic Response model for a farmland's 'Precision Farming' work state.
    """

    nitrogen_level: int | None = None
    ph_level: float | None = None


class BaseGameFarmlandStateModel(BaseModel):
    """
    Pydantic Response model for a farmland's 'Base Game' work state.
    """

    limed: bool | None = None
    fertilized: FertilizerStates | None = None


class FarmlandResponse(BaseModel):
    """
    Farmland Response model with its map data and work state.
    """

    id: UUID
    number: int
    name: str | None = None
    created_at: datetime

    size_ha: Decimal | None = None
    price_per_ha: Decimal | None = None
    price_scale: Decimal | None = None

    starting: bool
    owned: bool

    coordinates: list | None = None
    soil_types: SoilTypeValues | None = None
    area_types: dict[str, float] | None = None

    plowed: bool
    rolled: bool
    mulched: bool
    weeds: WeedStates = Field(default=WeedStates.NO_WEEDS)

    combined_into_number: int | None = None
    member_numbers: list[int] = Field(default_factory=list)
    field_size_ha: float = 0.0
    field_soil_types: SoilTypeValues | None = None
    field_outline: list[list[list[float]]] | None = None

    _base_state: BaseGameFarmlandStateModel | None = PrivateAttr(default=None)
    _precision_state: PrecisionFarmlandStateModel | None = PrivateAttr(default=None)

    def set_base_state(self, base_state: BaseGameFarmlandStateModel) -> None:
        self._base_state = base_state

    def set_precision_state(self, precision_state: PrecisionFarmlandStateModel) -> None:
        self._precision_state = precision_state

    @computed_field
    @property
    def price(self) -> float | None:
        """
        The total price to purchase this farmland: size_ha * price_per_ha * price_scale.
        """
        if self.size_ha is None or self.price_per_ha is None:
            return None
        scale = self.price_scale if self.price_scale is not None else 1
        return float(self.size_ha) * float(self.price_per_ha) * float(scale)

    @computed_field
    @property
    def is_farmable(self) -> bool:
        """
        Whether this farmland is farmable: starting plots always count, otherwise
        it's farmable when at least 95% of its area is classified as 'farmland'.
        """
        if self.starting:
            return True

        if not self.area_types:
            return False

        farmland_percent = next(
            (value for key, value in self.area_types.items() if key.lower() == "farmland"), 0
        )
        return farmland_percent >= FARMLAND_THRESHOLD

    @computed_field
    @property
    def limed(self) -> bool | None:
        return self._base_state.limed if self._base_state else None

    @computed_field
    @property
    def fertilized(self) -> FertilizerStates | None:
        return self._base_state.fertilized if self._base_state else None

    @computed_field
    @property
    def nitrogen_level(self) -> int | None:
        return self._precision_state.nitrogen_level if self._precision_state else None

    @computed_field
    @property
    def ph_level(self) -> float | None:
        return self._precision_state.ph_level if self._precision_state else None

    class Config:
        exclude_none = True


class FarmlandsResponse(BaseModel):
    """
    Response model for returning a list of farmlands.
    """

    farmlands: list[FarmlandResponse]
    count: int


class FarmlandUpdate(BaseModel):
    """
    Request model for updating a farmland's user label and work state.
    """

    name: str | None = None
    plowed: bool | None = None
    rolled: bool | None = None
    mulched: bool | None = None
    weeds: WeedStates | None = None
    limed: bool | None = None
    fertilized: FertilizerStates | None = None
    nitrogen_level: int | None = None
    ph_level: float | None = None


class FarmlandCombineRequest(BaseModel):
    """
    Request model for combining farmlands into a main farmland.
    """

    farmland_numbers: list[int] = Field(min_length=1)


class FarmlandUncombineRequest(BaseModel):
    """
    Request model for uncombining farmlands from a main farmland. An empty
    or omitted list splits the whole group.
    """

    farmland_numbers: list[int] | None = None
