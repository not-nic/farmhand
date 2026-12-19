"""
Python module containing a Nitrogen Calculator to plan a farmland's nitrogen.
"""

from dataclasses import dataclass, field

from src.api.constants import SoilTypes
from src.api.core.db.models import Crop, Farmland
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues
from src.api.services.calculations.game_values import (
    CHOPPED_STRAW_CREDIT_KG_HA,
    COVER_CROP_CREDIT_KG_HA,
    NITROGEN_SOURCE_VALUES,
    ORGANIC_DEFAULT_RATE,
    LayerRole,
    NitrogenSource,
)
from src.api.services.calculations.soil_zones import RateRange, SoilZones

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
    range: RateRange


@dataclass(frozen=True)
class NitrogenCredits:
    """
    The nitrogen credits from chopped straw and cover crops.
    """

    kg_per_ha: float
    total_kg: float


@dataclass(frozen=True)
class NitrogenLayer:
    """
    One computed layer of a nitrogen plan.
    """

    role: LayerRole
    pass_number: int
    source: NitrogenSource
    kg_per_ha: float
    kg_per_ha_range: RateRange
    total_kg: float
    kg_per_zone: SoilTypeValues
    liters: float
    liters_per_ha_range: RateRange
    cost: float
    applied: bool


@dataclass(frozen=True)
class NitrogenPlanResult:
    """
    A farmland's full nitrogen plan for a season.
    """

    target_kg: float
    target_range: RateRange
    credits: NitrogenCredits
    layers: list[NitrogenLayer] = field(default_factory=list)
    in_place_kg: float = 0.0
    balance_kg: float = 0.0


class NitrogenCalculator:
    """
    Calculates a farmland's nitrogen plan for a crop: the target, credits
    and layers. The last layer fills whatever remains of the target.
    """

    def __init__(self, crop: Crop, farmland: Farmland) -> None:
        self.crop = crop
        self.zones = SoilZones.from_field(farmland.field_soil_types, farmland.field_size_ha)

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
        rate = SoilZones.soil_rate(self.target_rates)
        kg = self.zones.total(rate)
        kg_per_ha = kg / self.zones.field_ha if self.zones.field_ha else 0.0
        return NitrogenTarget(kg=kg, kg_per_ha=kg_per_ha, range=self.zones.range_of(rate))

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
        total = self.zones.total(lambda _: per_ha)
        return NitrogenCredits(kg_per_ha=per_ha, total_kg=total)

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
            return NitrogenPlanResult(
                target_kg=0.0, target_range=RateRange(0.0, 0.0), credits=credits
            )

        to_apply = self._to_apply_per_zone(credits.kg_per_ha)
        layers = self._build_layers(to_apply, passes)

        applied_total = sum(layer.total_kg for layer in layers if layer.applied)
        return NitrogenPlanResult(
            target_kg=target.kg,
            target_range=target.range,
            credits=credits,
            layers=layers,
            in_place_kg=credits.total_kg + applied_total,
            balance_kg=max(0.0, target.kg - credits.total_kg - applied_total),
        )

    def layer_averages(
        self, layers: list[PlannedLayer], credits: NitrogenCredits, applied_kg: float
    ) -> list[float | None]:
        """
        Calculate the average to store for each requested layer.

        :param layers: (list[PlannedLayer]) the requested layers, in order.
        :param credits: (NitrogenCredits) the farmland's soil credits.
        :param applied_kg: (float) the kg already spread by applied layers.
        :return: (list[float | None]) the average per layer, None to use the default.
        """
        target = self.target()
        applied_average = applied_kg / self.zones.field_ha if self.zones.field_ha else 0.0
        remaining = max(0.0, target.kg_per_ha - applied_average)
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

    def _to_apply_per_zone(self, credit_per_ha: float) -> dict[SoilTypes, float]:
        return {
            zone.soil: max(0.0, getattr(self.target_rates, zone.soil.value, 0.0) - credit_per_ha)
            for zone in self.zones.zones
        }

    def _build_layers(
        self, to_apply: dict[SoilTypes, float], passes: list[NitrogenLayerSpec]
    ) -> list[NitrogenLayer]:
        remaining = dict(to_apply)
        pass_counts: dict[LayerRole, int] = {}
        layers = []

        for index, spec in enumerate(passes):
            is_last = index == len(passes) - 1
            source_values = NITROGEN_SOURCE_VALUES[spec.source]
            role = LayerRole.ORGANIC if source_values.organic else LayerRole.TOP_UP

            if spec.fixed_kg_per_zone is not None:
                rates = {
                    zone.soil: getattr(spec.fixed_kg_per_zone, zone.soil.value, None) or 0.0
                    for zone in self.zones.zones
                }
            elif is_last or not source_values.organic:
                rates = dict(remaining)
            else:
                rates = self._organic_rates(remaining, spec.average_kg_per_ha)

            pass_counts[role] = pass_counts.get(role, 0) + 1
            layers.append(
                self._layer_from_rates(role, pass_counts[role], spec.source, rates, spec.applied)
            )
            remaining = {
                soil: max(0.0, remaining[soil] - rates.get(soil, 0.0)) for soil in remaining
            }

        return layers

    def _organic_rates(
        self, cap: dict[SoilTypes, float], average_override: float | None
    ) -> dict[SoilTypes, float]:
        default_rates = {soil: getattr(ORGANIC_DEFAULT_RATE, soil.value) or 0.0 for soil in cap}
        capped_defaults = {soil: min(default_rates[soil], cap[soil]) for soil in cap}

        if average_override is None:
            return capped_defaults

        default_average = self.zones.average(SoilZones.mapping_rate(capped_defaults))
        if default_average <= 0:
            return capped_defaults

        factor = average_override / default_average
        scaled = {soil: max(0.0, default_rates[soil] * factor) for soil in cap}
        return {soil: min(scaled[soil], cap[soil]) for soil in cap}

    def _layer_from_rates(
        self,
        role: LayerRole,
        pass_number: int,
        source: NitrogenSource,
        rates: dict[SoilTypes, float],
        applied: bool,
    ) -> NitrogenLayer:
        source_values = NITROGEN_SOURCE_VALUES[source]
        rate_fn = SoilZones.mapping_rate(rates)

        total_kg = self.zones.total(rate_fn)
        kg_per_ha = self.zones.average(rate_fn)
        kg_per_ha_range = self.zones.range_of(rate_fn)
        kg_per_zone = SoilTypeValues(**{soil.value: rate for soil, rate in rates.items()})

        liters = total_kg / source_values.kg_n_per_liter if source_values.kg_n_per_liter else 0.0
        liters_rate = SoilZones.mapping_rate(
            {
                soil: (rate / source_values.kg_n_per_liter if source_values.kg_n_per_liter else 0.0)
                for soil, rate in rates.items()
            }
        )

        return NitrogenLayer(
            role=role,
            pass_number=pass_number,
            source=source,
            kg_per_ha=kg_per_ha,
            kg_per_ha_range=kg_per_ha_range,
            total_kg=total_kg,
            kg_per_zone=kg_per_zone,
            liters=liters,
            liters_per_ha_range=self.zones.range_of(liters_rate),
            cost=liters * source_values.price_per_liter,
            applied=applied,
        )
