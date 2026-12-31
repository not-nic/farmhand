"""
Python module containing a Nitrogen Calculator to plan a farmland's nitrogen.
"""

from dataclasses import dataclass, field
from uuid import UUID

from src.api.constants import NitrogenSource, NitrogenTiming
from src.api.core.db.models import Crop, Farmland, NitrogenPass
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues
from src.api.core.schema.validators import Validators
from src.api.services.calculations.game_values import (
    CHOPPED_STRAW_CREDIT_KG_HA,
    COVER_CROP_CREDIT_KG_HA,
    NITROGEN_SOURCE_VALUES,
    ORGANIC_DEFAULT_RATE,
)

__all__ = [
    "CalculatedPass",
    "NitrogenCalculator",
    "NitrogenPlanResult",
    "NitrogenTarget",
]


@dataclass(frozen=True)
class NitrogenTarget:
    """
    A farmland's nitrogen target.
    """

    kg: float
    kg_per_ha: float
    main_soil_kg_per_ha: float
    range: Range


@dataclass(frozen=True)
class CalculatedPass:
    """
    One pass of a nitrogen plan with its calculated amounts.
    """

    id: UUID | None
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float
    kg_per_ha_range: Range
    total_kg: float
    kg_per_soil: SoilTypeValues
    liters: float
    liters_per_ha_range: Range
    cost: float
    applied: bool
    timing: NitrogenTiming
    due_month: str | None
    fills_rest: bool
    allocated: bool


@dataclass(frozen=True)
class NitrogenPlanResult:
    """
    A farmland's full nitrogen plan for a season.
    """

    target_kg: float
    credits_kg_per_ha: float
    passes: list[CalculatedPass] = field(default_factory=list)
    target_kg_per_ha: float = 0.0
    in_place_kg_per_ha: float = 0.0
    nitrogen_targets: SoilTypeValues = field(default_factory=SoilTypeValues)
    planned_kg_per_ha: float = 0.0
    in_place_kg_per_soil: SoilTypeValues = field(default_factory=SoilTypeValues)
    organic_rate_kg_per_ha: float = 0.0

    @property
    def below_target_kg_per_ha(self) -> float:
        """
        :return: (float) how far the credits and planned passes are below the target, 0 once they reach it.
        """
        return max(0.0, self.target_kg_per_ha - self.planned_kg_per_ha)


class NitrogenCalculator:
    """
    Calculates a farmland's nitrogen plan for a crop, planted or not.
    """

    def __init__(self, crop: Crop, farmland: Farmland) -> None:
        self.crop = crop
        self.soil = farmland.soil_composition

    @property
    def target_rates(self) -> SoilTypeValues:
        """
        :return: (SoilTypeValues) the crop's nitrogen target per soil type.
        """
        return SoilTypeValues(**(self.crop.nitrogen_targets or {}))

    def target(self) -> NitrogenTarget:
        """
        Calculate the farmland's nitrogen target.

        :return: (NitrogenTarget) the computed target.
        """
        rates = self.target_rates
        kg = self.soil.total(rates)
        kg_per_ha = kg / self.soil.field_size_ha if self.soil.field_size_ha else 0.0
        return NitrogenTarget(
            kg=kg,
            kg_per_ha=kg_per_ha,
            main_soil_kg_per_ha=rates.get(self.soil.main),
            range=self.soil.min_max(rates),
        )

    @staticmethod
    def credits(chopped_straw: bool, cover_crop: bool) -> float:
        """
        Calculate the kg/ha the soil already holds, taken off every soil type's target.

        :param chopped_straw: (bool) whether the chopped straw credit applies.
        :param cover_crop: (bool) whether the farmland has a cover crop set.
        :return: (float) the credit in kg/ha.
        """
        return (CHOPPED_STRAW_CREDIT_KG_HA if chopped_straw else 0.0) + (
            COVER_CROP_CREDIT_KG_HA if cover_crop else 0.0
        )

    def build_plan(
        self,
        chopped_straw: bool,
        cover_crop: bool,
        passes: list[NitrogenPass],
        spread: dict[UUID, SoilTypeValues],
    ) -> NitrogenPlanResult:
        """
        Create the nitrogen plan for a crop.

        :param chopped_straw: (bool) whether the chopped straw credit applies.
        :param cover_crop: (bool) whether the farmland has a cover crop set.
        :param passes: (list[NitrogenPass]) the passes to plan, in order, saved or not.
        :param spread: (dict[UUID, SoilTypeValues]) the kg/ha recorded for each spread pass's id.
        :return: (NitrogenPlanResult) the computed plan.
        """
        target = self.target()
        credits = self.credits(chopped_straw, cover_crop)
        organic_rate = ORGANIC_DEFAULT_RATE.get(self.soil.main)

        if target.kg <= 0:
            return NitrogenPlanResult(
                target_kg=0.0, credits_kg_per_ha=credits, organic_rate_kg_per_ha=organic_rate
            )

        calculated = self._calculate_passes(credits, passes, spread)
        spread_passes = [item for item in calculated if item.applied]
        applied_kg_per_ha = sum(item.kg_per_ha for item in spread_passes)
        return NitrogenPlanResult(
            target_kg=target.kg,
            credits_kg_per_ha=credits,
            passes=calculated,
            target_kg_per_ha=target.main_soil_kg_per_ha,
            in_place_kg_per_ha=credits + applied_kg_per_ha,
            planned_kg_per_ha=credits + sum(item.kg_per_ha for item in calculated),
            in_place_kg_per_soil=SoilTypeValues(
                **{
                    soil.value: credits + sum(item.kg_per_soil.get(soil) for item in spread_passes)
                    for soil in self.soil.types
                }
            ),
            organic_rate_kg_per_ha=organic_rate,
            nitrogen_targets=SoilTypeValues(
                **{
                    soil.value: getattr(self.target_rates, soil.value)
                    for soil in self.soil.types
                    if self.soil.get(soil) > 0
                }
            ),
        )

    def _calculate_passes(
        self, credits: float, passes: list[NitrogenPass], spread: dict[UUID, SoilTypeValues]
    ) -> list[CalculatedPass]:
        """
        Calculate each pass in order, taking what it spreads off what the crop still needs.

        :param credits: (float) the kg/ha the soil already holds.
        :param passes: (list[NitrogenPass]) the passes to calculate, in order.
        :param spread: (dict[UUID, SoilTypeValues]) the kg/ha recorded for each spread pass's id.
        :return: (list[CalculatedPass]) the calculated passes.
        """
        targets = self.target_rates
        remaining = SoilTypeValues(
            **{soil.value: max(0.0, targets.get(soil) - credits) for soil in self.soil.types}
        )
        calculated = []

        for index, nitrogen_pass in enumerate(passes):
            is_last = index == len(passes) - 1
            is_spread = nitrogen_pass.id in spread
            if is_spread:
                rates = spread[nitrogen_pass.id]
            elif nitrogen_pass.source.is_organic and (
                nitrogen_pass.kg_per_ha is not None or not is_last
            ):
                rates = self._organic_rates(remaining, nitrogen_pass.kg_per_ha)
            elif nitrogen_pass.kg_per_ha is not None:
                rates = self._rates_at(remaining, nitrogen_pass.kg_per_ha)
            else:
                rates = remaining

            calculated.append(
                self._calculate_pass(
                    nitrogen_pass,
                    rates,
                    is_spread,
                    fills_rest=not is_spread and is_last and nitrogen_pass.kg_per_ha is None,
                )
            )
            remaining = remaining.minus(rates)

        return calculated

    def _rates_at(self, remaining: SoilTypeValues, main_soil_kg_per_ha: float) -> SoilTypeValues:
        """
        Spread a rate on the main soil type, scaling the other soil types by the same share.

        :param remaining: (SoilTypeValues) the kg/ha each soil type still needs.
        :param main_soil_kg_per_ha: (float) the kg/ha to spread on the main soil type.
        :return: (SoilTypeValues) the kg/ha per soil type, never more than it needs.
        """
        main_remaining = remaining.get(self.soil.main)
        share = min(1.0, main_soil_kg_per_ha / main_remaining) if main_remaining > 0 else 0.0
        return remaining.scaled(share)

    def _organic_rates(
        self, remaining: SoilTypeValues, main_soil_kg_per_ha: float | None
    ) -> SoilTypeValues:
        """
        Spread an organic source at its fixed rate per soil type, scaled to a rate on the main soil type.

        :param remaining: (SoilTypeValues) the kg/ha each soil type still needs.
        :param main_soil_kg_per_ha: (float | None) the kg/ha to spread on the main soil type, None for the default.
        :return: (SoilTypeValues) the kg/ha per soil type, never more than it needs.
        """
        main_default = ORGANIC_DEFAULT_RATE.get(self.soil.main)
        scale = 1.0
        if main_soil_kg_per_ha is not None:
            scale = main_soil_kg_per_ha / main_default if main_default > 0 else 0.0
        return SoilTypeValues(
            **{
                soil.value: min(remaining.get(soil), ORGANIC_DEFAULT_RATE.get(soil) * scale)
                for soil in self.soil.types
            }
        )

    def _due_month(self, nitrogen_pass: NitrogenPass) -> str | None:
        """
        Get the month a pass is due: the crop's first planting month, or for growth mineral passes the month before its first harvest month.

        :param nitrogen_pass: (NitrogenPass) the pass to get the due month for.
        :return: (str | None) the month name, None if the crop has no such month.
        """
        if nitrogen_pass.source.is_organic or nitrogen_pass.timing == NitrogenTiming.SOWING:
            return self.crop.planted_in[0] if self.crop.planted_in else None

        if not self.crop.harvested_in:
            return None
        return Validators.MONTHS[Validators.MONTHS.index(self.crop.harvested_in[0]) - 1]

    def _calculate_pass(
        self, nitrogen_pass: NitrogenPass, rates: SoilTypeValues, applied: bool, fills_rest: bool
    ) -> CalculatedPass:
        """
        Calculate a pass's total nitrogen, litres and cost.

        :param nitrogen_pass: (NitrogenPass) the pass to calculate.
        :param rates: (SoilTypeValues) the kg/ha it spreads per soil type.
        :param applied: (bool) whether the pass is already spread.
        :param fills_rest: (bool) whether the pass spreads whatever the crop still needs.
        :return: (CalculatedPass) the calculated pass.
        """
        source_values = NITROGEN_SOURCE_VALUES[nitrogen_pass.source]
        total_kg = self.soil.total(rates)
        liters = total_kg / source_values.kg_n_per_liter
        kg_range = self.soil.min_max(rates)

        return CalculatedPass(
            id=nitrogen_pass.id,
            pass_number=nitrogen_pass.pass_number,
            source=nitrogen_pass.source,
            kg_per_ha=rates.get(self.soil.main),
            kg_per_ha_range=kg_range,
            total_kg=total_kg,
            kg_per_soil=rates,
            liters=liters,
            liters_per_ha_range=Range(
                min=kg_range.min / source_values.kg_n_per_liter,
                max=kg_range.max / source_values.kg_n_per_liter,
            ),
            cost=liters * source_values.price_per_liter,
            applied=applied,
            timing=nitrogen_pass.timing,
            due_month=self._due_month(nitrogen_pass),
            fills_rest=fills_rest,
            allocated=nitrogen_pass.allocated,
        )
