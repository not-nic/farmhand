"""
Python module containing a Nitrogen Calculator to plan a farmland's nitrogen.
"""

from dataclasses import dataclass, field

from src.api.core.db.models import Crop, Farmland
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues
from src.api.services.calculations.game_values import (
    CHOPPED_STRAW_CREDIT_KG_HA,
    COVER_CROP_CREDIT_KG_HA,
    NITROGEN_SOURCE_VALUES,
    ORGANIC_DEFAULT_RATE,
    LayerRole,
    NitrogenSource,
)

__all__ = [
    "LayerRole",
    "NitrogenCalculator",
    "NitrogenCredits",
    "NitrogenLayer",
    "NitrogenLayerSpec",
    "NitrogenPlanResult",
    "NitrogenTarget",
    "PlannedLayer",
]


@dataclass(frozen=True)
class NitrogenLayerSpec:
    """
    A nitrogen layer to plan, and whether it's been applied.
    """

    source: NitrogenSource
    average_kg_per_ha: float | None = None
    applied: bool = False
    fixed_kg_per_zone: SoilTypeValues | None = None


@dataclass(frozen=True)
class PlannedLayer:
    """
    One layer of a nitrogen plan update.
    """

    role: LayerRole
    source: NitrogenSource
    kg_per_ha: float | None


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
class NitrogenCredits:
    """
    The nitrogen credits from chopped straw and cover crops.
    """

    kg_per_ha: float


@dataclass(frozen=True)
class NitrogenLayer:
    """
    One computed layer of a nitrogen plan.
    """

    role: LayerRole
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float
    kg_per_ha_range: Range
    total_kg: float
    kg_per_zone: SoilTypeValues
    liters: float
    liters_per_ha_range: Range
    cost: float
    applied: bool


@dataclass(frozen=True)
class NitrogenPlanResult:
    """
    A farmland's full nitrogen plan for a season.
    """

    target_kg: float
    credits: NitrogenCredits
    layers: list[NitrogenLayer] = field(default_factory=list)
    target_kg_per_ha: float = 0.0
    in_place_kg_per_ha: float = 0.0
    nitrogen_targets: SoilTypeValues = field(default_factory=SoilTypeValues)


class NitrogenCalculator:
    """
    Calculates a farmland's nitrogen plan for a crop: the target, credits
    and layers. The last layer fills whatever remains of the target.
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

    def main_soil_rate(self, kg_per_zone: SoilTypeValues) -> float:
        """
        Get the kg/ha of the soil type covering the most of the farmland.

        :param kg_per_zone: (SoilTypeValues) the kg/ha per soil type.
        :return: (float) the main soil type's kg/ha.
        """
        return kg_per_zone.get(self.soil.main)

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

    def credits(self, chopped_straw: bool, cover_crop: bool) -> NitrogenCredits:
        """
        Calculate the soil credits taken off every zone's target.

        :param chopped_straw: (bool) whether the chopped straw credit applies.
        :param cover_crop: (bool) whether the farmland has a cover crop set.
        :return: (NitrogenCredits) the farmland's soil credits.
        """
        per_ha = (CHOPPED_STRAW_CREDIT_KG_HA if chopped_straw else 0.0) + (
            COVER_CROP_CREDIT_KG_HA if cover_crop else 0.0
        )
        return NitrogenCredits(kg_per_ha=per_ha)

    def build_plan(
        self, chopped_straw: bool, cover_crop: bool, passes: list[NitrogenLayerSpec]
    ) -> NitrogenPlanResult:
        """
        Create the nitrogen plan for a crop.

        :param chopped_straw: (bool) whether the chopped straw credit applies.
        :param cover_crop: (bool) whether the farmland has a cover crop set.
        :param passes: (list[NitrogenLayerSpec]) the layers to plan, in order.
        :return: (NitrogenPlanResult) the computed plan.
        """
        target = self.target()
        credits = self.credits(chopped_straw, cover_crop)

        if target.kg <= 0:
            return NitrogenPlanResult(target_kg=0.0, credits=credits)

        to_apply = self._to_apply_per_soil(credits.kg_per_ha)
        layers = self._build_layers(to_apply, passes)

        applied_kg_per_ha = sum(layer.kg_per_ha for layer in layers if layer.applied)
        return NitrogenPlanResult(
            target_kg=target.kg,
            credits=credits,
            layers=layers,
            target_kg_per_ha=target.main_soil_kg_per_ha,
            in_place_kg_per_ha=credits.kg_per_ha + applied_kg_per_ha,
            nitrogen_targets=SoilTypeValues(
                **{
                    soil.value: getattr(self.target_rates, soil.value)
                    for soil in self.soil.types
                    if self.soil.get(soil) > 0
                }
            ),
        )

    def layer_averages(
        self, layers: list[PlannedLayer], credits: NitrogenCredits, applied_kg_per_ha: float
    ) -> list[float | None]:
        """
        Calculate the average to store for each requested layer.

        :param layers: (list[PlannedLayer]) the requested layers, in order.
        :param credits: (NitrogenCredits) the farmland's soil credits.
        :param applied_kg_per_ha: (float) the kg/ha already spread on the main soil type.
        :return: (list[float | None]) the average per layer, None to use the default.
        """
        target = self.target()
        remaining = max(0.0, target.main_soil_kg_per_ha - applied_kg_per_ha)
        available = max(0.0, remaining - credits.kg_per_ha)

        top_up_override = next(
            (
                layer.kg_per_ha
                for layer in layers
                if layer.role == LayerRole.TOP_UP and layer.kg_per_ha is not None
            ),
            None,
        )

        averages = []
        for layer in layers:
            if layer.role == LayerRole.TOP_UP:
                averages.append(None)
            elif top_up_override is not None:
                averages.append(
                    self.organic_average_for_top_up_edit(
                        remaining, credits.kg_per_ha, top_up_override
                    )
                )
            elif layer.kg_per_ha is not None:
                averages.append(self.clamp_average(layer.kg_per_ha, available))
            else:
                averages.append(None)
        return averages

    @staticmethod
    def clamp_average(average_kg_per_ha: float, target_average_kg_per_ha: float) -> float:
        """
        Clamp an entered average between 0 and the target average.

        :param average_kg_per_ha: (float) the value to clamp.
        :param target_average_kg_per_ha: (float) the upper bound.
        :return: (float) the clamped value.
        """
        return max(0.0, min(average_kg_per_ha, target_average_kg_per_ha))

    def organic_average_for_top_up_edit(
        self, target_average_kg_per_ha: float, credits_per_ha: float, new_top_up_average: float
    ) -> float:
        """
        Calculate the organic average left after a top-up edit.

        :param target_average_kg_per_ha: (float) the farmland's target average.
        :param credits_per_ha: (float) the farmland's credit per ha.
        :param new_top_up_average: (float) the top-up average the user entered.
        :return: (float) the organic average.
        """
        available = max(0.0, target_average_kg_per_ha - credits_per_ha)
        implied = available - new_top_up_average
        return self.clamp_average(implied, available)

    def _to_apply_per_soil(self, credit_per_ha: float) -> SoilTypeValues:
        targets = self.target_rates
        return SoilTypeValues(
            **{soil.value: max(0.0, targets.get(soil) - credit_per_ha) for soil in self.soil.types}
        )

    def _build_layers(
        self, to_apply: SoilTypeValues, passes: list[NitrogenLayerSpec]
    ) -> list[NitrogenLayer]:
        remaining = to_apply
        pass_counts: dict[LayerRole, int] = {}
        layers = []

        for index, spec in enumerate(passes):
            is_last = index == len(passes) - 1
            source_values = NITROGEN_SOURCE_VALUES[spec.source]
            role = LayerRole.ORGANIC if source_values.organic else LayerRole.TOP_UP

            if spec.fixed_kg_per_zone is not None:
                rates = SoilTypeValues(
                    **{soil.value: spec.fixed_kg_per_zone.get(soil) for soil in self.soil.types}
                )
            elif is_last or not source_values.organic:
                rates = remaining
            else:
                rates = self._organic_rates(remaining, spec.average_kg_per_ha)

            pass_counts[role] = pass_counts.get(role, 0) + 1
            layers.append(
                self._layer_from_rates(role, pass_counts[role], spec.source, rates, spec.applied)
            )
            remaining = SoilTypeValues(
                **{
                    soil.value: max(0.0, remaining.get(soil) - rates.get(soil))
                    for soil in self.soil.types
                }
            )

        return layers

    def _organic_rates(
        self, cap: SoilTypeValues, main_soil_override: float | None
    ) -> SoilTypeValues:
        """
        Calculate an organic layer's rate per soil type, filling every soil by the same share as the main one.

        :param cap: (SoilTypeValues) the most each soil type can take.
        :param main_soil_override: (float | None) the main soil type's entered rate, None to use its default.
        :return: (SoilTypeValues) the kg/ha per soil type.
        """
        main_cap = cap.get(self.soil.main)
        main_kg = (
            ORGANIC_DEFAULT_RATE.get(self.soil.main)
            if main_soil_override is None
            else main_soil_override
        )
        share = min(1.0, main_kg / main_cap) if main_cap > 0 else 0.0
        return SoilTypeValues(**{soil.value: cap.get(soil) * share for soil in self.soil.types})

    def _layer_from_rates(
        self,
        role: LayerRole,
        pass_number: int,
        source: NitrogenSource,
        rates: SoilTypeValues,
        applied: bool,
    ) -> NitrogenLayer:
        source_values = NITROGEN_SOURCE_VALUES[source]
        total_kg = self.soil.total(rates)
        liters = total_kg / source_values.kg_n_per_liter if source_values.kg_n_per_liter else 0.0
        liters_per_ha = SoilTypeValues(
            **{
                soil.value: (
                    rates.get(soil) / source_values.kg_n_per_liter
                    if source_values.kg_n_per_liter
                    else 0.0
                )
                for soil in self.soil.types
            }
        )

        return NitrogenLayer(
            role=role,
            pass_number=pass_number,
            source=source,
            kg_per_ha=rates.get(self.soil.main),
            kg_per_ha_range=self.soil.min_max(rates),
            total_kg=total_kg,
            kg_per_zone=rates,
            liters=liters,
            liters_per_ha_range=self.soil.min_max(liters_per_ha),
            cost=liters * source_values.price_per_liter,
            applied=applied,
        )
