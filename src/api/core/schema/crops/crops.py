from pydantic import BaseModel, field_validator

from src.api.core.schema.validators import Validators


class CropModel(BaseModel):
    """
    Pydantic model for Farming Simulator Crops.
    """

    type: str
    yield_per_ha: int
    seeds_per_ha: int
    nitrogen_per_kg_ha: int | None
    price: float

    growth_stages: int
    growth_duration: int
    root_crop: bool

    planted_in: str
    harvested_in: str

    nitrogen_targets: dict[str, float] | None = None
    yield_potential: dict[str, float] | None = None

    @field_validator("planted_in", "harvested_in", mode="before")
    def validate_months(cls, value):
        return Validators.validate_months(value)


class CropResponse(CropModel):
    """
    Response model for a singular crop, including its database id.
    """

    id: int


class CropsResponse(BaseModel):
    """
    Response model for returning all crops.
    """

    crops: list[CropResponse]
    count: int
