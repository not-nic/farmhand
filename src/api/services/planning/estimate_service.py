"""
Python module containing an Estimate Service to estimate a crop's yield and income on a farmland.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FlagKind
from src.api.core.db.models import Crop, Farmland
from src.api.core.schema.farmlands.metrics import (
    FertilizerUsageModel,
    MetricsResponseModel,
    PotentialYieldModel,
    SeedUsageModel,
    TargetNitrogenModel,
)
from src.api.services.calculations.fertilizer import (
    calculate_fertilizer_cost,
    calculate_fertilizer_usage,
)
from src.api.services.calculations.nitrogen import NitrogenCalculator
from src.api.services.calculations.seeds import SeedCalculator
from src.api.services.calculations.yields import YieldCalculator
from src.api.services.planning.flag_service import FlagService
from src.api.services.planning.lime_plan_service import LimePlanService
from src.api.services.planning.nitrogen_plan_service import NitrogenPlanService


class EstimateService:
    """
    Service for a crop's yield, seed, fertiliser and income estimates.
    """

    def __init__(self, flags: FlagService, nitrogen_plan: NitrogenPlanService) -> None:
        self.flags = flags
        self.nitrogen_plan = nitrogen_plan

    @classmethod
    def from_db(cls, db: AsyncSession) -> EstimateService:
        """
        Create the service from a database session.

        :param db: (AsyncSession) the database session.
        :return: (EstimateService) the service.
        """
        nitrogen = NitrogenPlanService.from_db(db)
        return cls(FlagService(LimePlanService(), nitrogen), nitrogen)

    def build_estimates(
        self,
        farmland: Farmland,
        crop: Crop,
        outstanding: frozenset[FlagKind] | None = None,
    ) -> MetricsResponseModel:
        """
        Build the yield, seed, fertiliser and income estimates for a crop on a farmland.

        :param farmland: (Farmland) the farmland to estimate for.
        :param crop: (Crop) the crop to estimate for.
        :param outstanding: (frozenset[FlagKind] | None) flags still to do, taken from the active season when None.
        :return: (MetricsResponseModel) the estimates.
        """
        if outstanding is None:
            outstanding = self.flags.get_outstanding(farmland.active_season)

        seed_plan = SeedCalculator(crop, farmland).build_plan()
        yield_calculator = YieldCalculator(crop, farmland)
        estimated_yield = yield_calculator.calculate_yield(
            outstanding, seed_plan.yield_factor_by_soil
        )
        harvest_value = yield_calculator.estimate_harvest_value(estimated_yield)

        is_precision_farming = farmland.is_precision_farming
        if is_precision_farming:
            top_up = self.nitrogen_plan.top_up_estimate(farmland, crop)
            fertilizer_usage = top_up.liters if top_up else 0.0
            fertilizer_costs = top_up.cost if top_up else 0.0
        else:
            fertilizer_usage = calculate_fertilizer_usage(farmland.field_size_ha)
            fertilizer_costs = calculate_fertilizer_cost(fertilizer_usage)

        harvest_income = YieldCalculator.estimate_harvest_income(
            harvest_value, seed_plan.cost, fertilizer_costs
        )

        target_nitrogen = None
        target_ph = None
        if is_precision_farming:
            target_nitrogen = self._build_target_nitrogen(farmland, crop)
            target_ph = yield_calculator.target_ph

        return MetricsResponseModel(
            estimated_yield=PotentialYieldModel(
                potential_yield=estimated_yield, harvest_value=harvest_value
            ),
            estimated_seed_usage=SeedUsageModel(
                seed_usage=seed_plan.liters,
                seed_costs=seed_plan.cost,
                rate_range=seed_plan.rate_range,
            ),
            estimated_fertilizer_usage=FertilizerUsageModel(
                fertilizer_usage=fertilizer_usage, fertilizer_costs=fertilizer_costs
            ),
            estimated_harvest_income=harvest_income,
            target_nitrogen=target_nitrogen,
            target_ph=target_ph,
        )

    @staticmethod
    def _build_target_nitrogen(farmland: Farmland, crop: Crop) -> TargetNitrogenModel:
        """
        Build a farmland's target nitrogen estimate.

        :param farmland: (Farmland) the farmland to estimate for.
        :param crop: (Crop) the crop to estimate for.
        :return: (TargetNitrogenModel) the target nitrogen.
        """
        target = NitrogenCalculator(crop, farmland).target()
        return TargetNitrogenModel(average_kg_ha=target.kg_per_ha, range=target.range)
