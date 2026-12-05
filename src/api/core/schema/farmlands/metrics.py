"""
Pydantic schema for farmland metrics.
"""

from pydantic import BaseModel


class PotentialYieldModel(BaseModel):
    """
    Pydantic model for the potential yield and harvest value of a crop on a farmland.
    """

    potential_yield: float
    harvest_value: float


class SeedUsageModel(BaseModel):
    """
    Pydantic model for the estimated seed usage and
    costs for planting a crop on a farmland.
    """

    seed_usage: float
    seed_costs: float


class FertilizerUsageModel(BaseModel):
    """
    Pydantic model for the estimated fertilizer usage
    and costs for fertilizing a farmland.
    """

    fertilizer_usage: float
    fertilizer_costs: float


class MetricsResponseModel(BaseModel):
    """
    Pydantic model to create the metrics response
    """

    estimated_yield: PotentialYieldModel
    estimated_seed_usage: SeedUsageModel
    estimated_fertilizer_usage: FertilizerUsageModel
    estimated_harvest_income: float
    target_nitrogen_kg_ha: float | None = None
    target_ph: float | None = None
