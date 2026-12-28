"""
Pydantic schema for farmland metrics.
"""

from pydantic import BaseModel

from src.api.core.schema.precision_farming.precision_farming import Range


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
    rate_range: Range | None = None


class FertilizerUsageModel(BaseModel):
    """
    Pydantic model for the estimated fertilizer usage
    and costs for fertilizing a farmland.
    """

    fertilizer_usage: float
    fertilizer_costs: float


class TargetNitrogenModel(BaseModel):
    """
    Pydantic model for a Precision Farming farmland's target nitrogen: the
    farmland average and the range across its major soil zones.
    """

    average_kg_ha: float
    range: Range


class MetricsResponseModel(BaseModel):
    """
    Pydantic model to create the metrics response
    """

    estimated_yield: PotentialYieldModel
    estimated_seed_usage: SeedUsageModel
    estimated_fertilizer_usage: FertilizerUsageModel
    estimated_harvest_income: float
    target_nitrogen: TargetNitrogenModel | None = None
    target_ph: float | None = None
