"""
Python module containing a Nitrogen Plan Service to plan, update and apply a farmland's nitrogen layers.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FarmTypes, FieldEventKind
from src.api.core.db.models import Crop, Farmland, SeasonFarmland
from src.api.core.db.models import (
    NitrogenLayer as NitrogenLayerModel,
)
from src.api.core.db.models.seasons import SeasonFarmlandEvent
from src.api.core.repositories import (
    NitrogenLayerRepository,
    SeasonFarmlandEventRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.repositories.nitrogen_layer_repository import NitrogenLayerValues
from src.api.core.schema.seasons.planning import (
    NitrogenAppliedPayload,
    NitrogenCreditsResponse,
    NitrogenLayerResponse,
    NitrogenLayerUpdate,
    NitrogenPlanResponse,
    NitrogenPlanUpdate,
    Range,
    SourceOptionsResponse,
)
from src.api.services.calculations.game_values import (
    NITROGEN_SOURCE_VALUES,
    LayerRole,
    NitrogenSource,
)
from src.api.services.calculations.nitrogen import (
    NitrogenCalculator,
    NitrogenLayer,
    NitrogenLayerSpec,
    NitrogenPlanResult,
    PlannedLayer,
)


class NitrogenPlanLockedError(Exception):
    """
    Raised when a nitrogen plan update would change an applied layer.
    """


class NitrogenPlanService:
    """
    Service for a farmland's nitrogen plan: building, updating and applying its layers.
    """

    DEFAULT_ORGANIC_SOURCE = NitrogenSource.SLURRY
    DEFAULT_TOP_UP_SOURCE = NitrogenSource.LIQUID_FERTILIZER
    DEFAULT_ORGANIC_TOP_UP_SOURCE = NitrogenSource.MANURE
    ORGANIC_SOURCES = (NitrogenSource.SLURRY, NitrogenSource.MANURE, NitrogenSource.DIGESTATE)
    TOP_UP_SOURCES = (NitrogenSource.LIQUID_FERTILIZER, NitrogenSource.SOLID_FERTILIZER)

    def __init__(
        self,
        seasons: SeasonRepository,
        season_farmlands: SeasonFarmlandRepository,
        events: SeasonFarmlandEventRepository,
        layers: NitrogenLayerRepository,
    ) -> None:
        self.seasons = seasons
        self.season_farmlands = season_farmlands
        self.events = events
        self.layers = layers

    @classmethod
    def from_db(cls, db: AsyncSession) -> NitrogenPlanService:
        """
        Create the service from a database session.

        :param db: (AsyncSession) the database session.
        :return: (NitrogenPlanService) the service.
        """
        return cls(
            SeasonRepository(db),
            SeasonFarmlandRepository(db),
            SeasonFarmlandEventRepository(db),
            NitrogenLayerRepository(db),
        )

    def plan(self, season_farmland: SeasonFarmland) -> NitrogenPlanResult | None:
        """
        Calculate a farmland's nitrogen plan for its season.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (NitrogenPlanResult | None) the nitrogen plan, None on a base game farm or with no crop.
        """
        farmland = season_farmland.farmland
        if farmland.farm.farm_type != FarmTypes.PRECISION_FARMING or season_farmland.crop is None:
            return None

        stored_layers = season_farmland.layers
        passes = (
            self._passes_from_layers(season_farmland, stored_layers)
            if stored_layers
            else self._default_passes(farmland.organic)
        )

        calculator = NitrogenCalculator(season_farmland.crop, farmland)
        return calculator.build_plan(
            season_farmland.chopped_straw, season_farmland.cover_crop_id is not None, passes
        )

    def response(
        self, season_farmland: SeasonFarmland, result: NitrogenPlanResult | None
    ) -> NitrogenPlanResponse | None:
        """
        Build a farmland's nitrogen plan response.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param result: (NitrogenPlanResult | None) the nitrogen plan.
        :return: (NitrogenPlanResponse | None) the nitrogen plan response.
        """
        if result is None:
            return None

        farmland = season_farmland.farmland
        organic_sources = list(self.ORGANIC_SOURCES)
        top_up_sources = organic_sources if farmland.organic else list(self.TOP_UP_SOURCES)

        return NitrogenPlanResponse(
            no_nitrogen_needed=result.target_kg <= 0,
            credits=NitrogenCreditsResponse(
                chopped_straw=season_farmland.chopped_straw,
                cover_crop=(
                    season_farmland.cover_crop.fruit_type if season_farmland.cover_crop else None
                ),
                kg_per_ha=result.credits.kg_per_ha,
            ),
            layers=self._layers_to_response(season_farmland, season_farmland.layers, result.layers),
            target_kg_per_ha=result.target_kg_per_ha,
            in_place_kg_per_ha=result.in_place_kg_per_ha,
            nitrogen_targets=result.nitrogen_targets,
            source_options=SourceOptionsResponse(organic=organic_sources, top_up=top_up_sources),
        )

    async def update(
        self, season_farmland: SeasonFarmland, update: NitrogenPlanUpdate
    ) -> NitrogenPlanResponse:
        """
        Update a farmland's nitrogen layers, keeping any applied layers.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param update: (NitrogenPlanUpdate) the new layers and chopped straw flag.
        :return: (NitrogenPlanResponse) the updated nitrogen plan.
        :raises: ValueError if the farm isn't Precision Farming, there's no crop, or a layer is invalid.
        :raises: NitrogenPlanLockedError if the update changes an applied layer.
        """
        farmland = season_farmland.farmland
        if farmland.farm.farm_type != FarmTypes.PRECISION_FARMING:
            raise ValueError("Nitrogen plans are only available on Precision Farming farms.")
        if season_farmland.crop is None:
            raise ValueError("This farmland has no crop assigned for this season.")

        stored_layers = season_farmland.layers
        applied_events = season_farmland.applied_nitrogen_events
        self._check_applied_layers_unchanged(stored_layers, applied_events, update.layers)
        self._validate_layer_sources(farmland.organic, update.layers)

        chopped_straw = (
            update.chopped_straw
            if update.chopped_straw is not None
            else season_farmland.chopped_straw
        )

        calculator = NitrogenCalculator(season_farmland.crop, farmland)
        credits = calculator.credits(chopped_straw, season_farmland.cover_crop_id is not None)
        applied_kg_per_ha = sum(
            calculator.main_soil_rate(
                NitrogenAppliedPayload.model_validate(event.payload).kg_per_zone
            )
            for event in applied_events.values()
            if event.payload
        )
        planned_layers = [
            PlannedLayer(role=layer.role, source=layer.source, kg_per_ha=layer.kg_per_ha)
            for layer in update.layers
        ]
        averages = calculator.layer_averages(planned_layers, credits, applied_kg_per_ha)
        layer_values = self._layer_values_for_update(
            update.layers, averages, stored_layers, applied_events
        )

        if update.chopped_straw is not None:
            await self.season_farmlands.update(season_farmland, chopped_straw=update.chopped_straw)

        keep_ids = {layer.id for layer in stored_layers if layer.id in applied_events}
        await self.layers.delete_for_season_farmland(season_farmland.id, keep_ids)
        await self.layers.bulk_create(season_farmland.id, layer_values)
        await self.season_farmlands.save()
        await self.season_farmlands.refresh(season_farmland, ["layers"])

        return self.response(season_farmland, self.plan(season_farmland))

    async def apply_layer(
        self, season_farmland: SeasonFarmland, layer_id: UUID | None, pass_number: int | None
    ) -> None:
        """
        Mark a nitrogen layer as applied.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param layer_id: (UUID | None) the layer to apply.
        :param pass_number: (int | None) the layer's pass number, when no layer_id is given.
        :raises: LookupError if the layer doesn't exist.
        :raises: ValueError if there's no crop, no layer is given, or it's already applied.
        """
        if season_farmland.crop is None:
            raise ValueError("This farmland has no crop assigned for this season.")
        if layer_id is None and pass_number is None:
            raise ValueError("A 'nitrogen_applied' event needs a layer_id or pass_number.")

        stored_layers = season_farmland.layers
        if not stored_layers:
            stored_layers = await self._save_default_layers(season_farmland)

        if layer_id is not None:
            db_layer = next((layer for layer in stored_layers if layer.id == layer_id), None)
            if db_layer is None:
                raise LookupError(f"Nitrogen layer '{layer_id}' not found.")
        else:
            db_layer = self._stored_layer_at_pass(stored_layers, pass_number)
            if db_layer is None:
                raise ValueError(f"No nitrogen layer found for pass number '{pass_number}'.")

        if db_layer.id in season_farmland.applied_nitrogen_events:
            raise ValueError(f"Nitrogen layer '{db_layer.id}' is already applied.")

        specs = self._passes_from_layers(season_farmland, stored_layers)
        calculator = NitrogenCalculator(season_farmland.crop, season_farmland.farmland)
        plan = calculator.build_plan(
            season_farmland.chopped_straw, season_farmland.cover_crop_id is not None, specs
        )
        computed = plan.layers[stored_layers.index(db_layer)]

        payload = NitrogenAppliedPayload(
            layer_id=db_layer.id,
            source=db_layer.source,
            kg_per_zone=computed.kg_per_zone,
            total_kg=computed.total_kg,
        )
        await self.events.create_event(
            season_farmland.id, FieldEventKind.NITROGEN_APPLIED, payload.model_dump(mode="json")
        )

    async def top_up_estimate(self, farmland: Farmland, crop: Crop) -> NitrogenLayer | None:
        """
        Estimate a farmland's top-up fertiliser layer for a crop.

        :param farmland: (Farmland) the farmland to estimate for.
        :param crop: (Crop) the crop to estimate for.
        :return: (NitrogenLayer | None) the top-up layer, or None if there are no layers.
        """
        chopped_straw = False
        cover_crop = False
        passes = self._default_passes(farmland.organic)

        active_season = await self.seasons.get_active(farmland.farm_id)
        if active_season is not None:
            season_farmland = await self.season_farmlands.get_by_season_and_farmland(
                active_season.id, farmland.id
            )
            if season_farmland is not None:
                chopped_straw = season_farmland.chopped_straw
                cover_crop = season_farmland.cover_crop_id is not None
                if season_farmland.layers:
                    passes = self._passes_from_layers(season_farmland, season_farmland.layers)

        calculator = NitrogenCalculator(crop, farmland)
        plan = calculator.build_plan(chopped_straw, cover_crop, passes)
        return plan.layers[-1] if plan.layers else None

    def _default_passes(self, organic: bool) -> list[NitrogenLayerSpec]:
        """
        Get the default nitrogen layers for a farmland.

        :param organic: (bool) if the farmland is organic.
        :return: (list[NitrogenLayerSpec]) the default layers.
        """
        top_up_source = (
            self.DEFAULT_ORGANIC_TOP_UP_SOURCE if organic else self.DEFAULT_TOP_UP_SOURCE
        )
        return [
            NitrogenLayerSpec(source=self.DEFAULT_ORGANIC_SOURCE),
            NitrogenLayerSpec(source=top_up_source),
        ]

    def _passes_from_layers(
        self, season_farmland: SeasonFarmland, stored_layers: list[NitrogenLayerModel]
    ) -> list[NitrogenLayerSpec]:
        """
        Convert a farmland's stored layers into calculator layers.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param stored_layers: (list[NitrogenLayer]) the stored layers.
        :return: (list[NitrogenLayerSpec]) the calculator layers.
        """
        applied_events = season_farmland.applied_nitrogen_events
        specs = []
        for layer in stored_layers:
            event = applied_events.get(layer.id)
            fixed_kg_per_zone = None
            if event is not None and event.payload:
                fixed_kg_per_zone = NitrogenAppliedPayload.model_validate(event.payload).kg_per_zone
            specs.append(
                NitrogenLayerSpec(
                    source=layer.source,
                    average_kg_per_ha=layer.kg_per_ha,
                    applied=event is not None,
                    fixed_kg_per_zone=fixed_kg_per_zone,
                )
            )
        return specs

    def _layers_to_response(
        self,
        season_farmland: SeasonFarmland,
        stored_layers: list[NitrogenLayerModel],
        computed_layers: list[NitrogenLayer],
    ) -> list[NitrogenLayerResponse]:
        """
        Build the response for each nitrogen layer.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :param stored_layers: (list[NitrogenLayer]) the stored layers, empty for the default plan.
        :param computed_layers: (list[NitrogenLayer]) the calculated layers.
        :return: (list[NitrogenLayerResponse]) the layer responses.
        """
        applied_events = season_farmland.applied_nitrogen_events
        responses = []

        for index, computed in enumerate(computed_layers):
            db_layer = stored_layers[index] if index < len(stored_layers) else None
            event = applied_events.get(db_layer.id) if db_layer else None

            responses.append(
                NitrogenLayerResponse(
                    id=db_layer.id if db_layer else None,
                    role=computed.role,
                    pass_number=computed.pass_number,
                    source=computed.source,
                    kg_per_ha=computed.kg_per_ha,
                    kg_per_ha_range=Range.from_rate_range(computed.kg_per_ha_range),
                    liters=computed.liters,
                    liters_per_ha_range=Range.from_rate_range(computed.liters_per_ha_range),
                    cost=computed.cost,
                    applied=computed.applied,
                    event_id=event.id if event else None,
                )
            )
        return responses

    def _validate_layer_sources(self, organic: bool, layers: list[NitrogenLayerUpdate]) -> None:
        """
        Check each layer's source matches its role and the farmland.

        :param organic: (bool) if the farmland is organic.
        :param layers: (list[NitrogenLayerUpdate]) the requested layers.
        :raises: ValueError if a layer's source or role is invalid.
        """
        if not layers:
            raise ValueError("A nitrogen plan needs at least one layer.")

        for layer in layers:
            source_is_organic = layer.source in self.ORGANIC_SOURCES
            if layer.role == LayerRole.ORGANIC and not source_is_organic:
                raise ValueError(f"'{layer.source.value}' is not an organic source.")
            if layer.role == LayerRole.TOP_UP and source_is_organic:
                raise ValueError(f"'{layer.source.value}' is not a fertiliser source.")

        top_up_layers = [layer for layer in layers if layer.role == LayerRole.TOP_UP]
        if organic and top_up_layers:
            raise ValueError("An organic farmland's layers must all be organic.")
        if not organic and len(top_up_layers) != 1:
            raise ValueError("A non-organic farmland needs exactly one top-up layer.")

    def _check_applied_layers_unchanged(
        self,
        stored_layers: list[NitrogenLayerModel],
        applied_events: dict[UUID, SeasonFarmlandEvent],
        requested_layers: list[NitrogenLayerUpdate],
    ) -> None:
        """
        Check a nitrogen plan update doesn't change an applied layer.

        :param stored_layers: (list[NitrogenLayer]) the stored layers.
        :param applied_events: (dict[UUID, SeasonFarmlandEvent]) the applied layers' events.
        :param requested_layers: (list[NitrogenLayerUpdate]) the requested layers.
        :raises: NitrogenPlanLockedError if an applied layer would change.
        """
        applied_layers = [layer for layer in stored_layers if layer.id in applied_events]

        for layer in applied_layers:
            index = layer.pass_number - 1
            requested = requested_layers[index] if 0 <= index < len(requested_layers) else None
            if requested is None:
                raise NitrogenPlanLockedError(
                    f"Nitrogen layer '{layer.id}' is applied and can't be left out or reordered."
                )
            if requested.role != layer.role or requested.source != layer.source:
                raise NitrogenPlanLockedError(
                    f"Nitrogen layer '{layer.id}' is applied and can't be changed."
                )
            if requested.kg_per_ha is not None:
                raise NitrogenPlanLockedError(
                    f"Nitrogen layer '{layer.id}' is applied; its amount can't be edited."
                )

        if any(layer.role == LayerRole.ORGANIC for layer in applied_layers):
            top_up_edited = any(
                layer.role == LayerRole.TOP_UP and layer.kg_per_ha is not None
                for layer in requested_layers
            )
            if top_up_edited:
                raise NitrogenPlanLockedError(
                    "The top-up amount can't be edited while an organic layer is applied."
                )

    async def _save_default_layers(
        self, season_farmland: SeasonFarmland
    ) -> list[NitrogenLayerModel]:
        """
        Save a farmland's default nitrogen layers.

        :param season_farmland: (SeasonFarmland) the farmland's season.
        :return: (list[NitrogenLayer]) the saved layers.
        """
        default_passes = self._default_passes(season_farmland.farmland.organic)
        layer_values = [
            NitrogenLayerValues(
                role=(
                    LayerRole.ORGANIC
                    if NITROGEN_SOURCE_VALUES[spec.source].organic
                    else LayerRole.TOP_UP
                ),
                pass_number=index,
                source=spec.source,
                kg_per_ha=spec.average_kg_per_ha,
            )
            for index, spec in enumerate(default_passes, start=1)
        ]
        await self.layers.delete_for_season_farmland(season_farmland.id, set())
        return await self.layers.bulk_create(season_farmland.id, layer_values)

    def _layer_values_for_update(
        self,
        requested_layers: list[NitrogenLayerUpdate],
        averages: list[float | None],
        stored_layers: list[NitrogenLayerModel],
        applied_events: dict[UUID, SeasonFarmlandEvent],
    ) -> list[NitrogenLayerValues]:
        """
        Build the values to store for each unapplied layer.

        :param requested_layers: (list[NitrogenLayerUpdate]) the requested layers.
        :param averages: (list[float | None]) each layer's average.
        :param stored_layers: (list[NitrogenLayer]) the stored layers.
        :param applied_events: (dict[UUID, SeasonFarmlandEvent]) the applied layers' events.
        :return: (list[NitrogenLayerValues]) the values to store.
        """
        layer_values = []
        for index, (layer_update, average) in enumerate(
            zip(requested_layers, averages, strict=True), start=1
        ):
            stored_layer = self._stored_layer_at_pass(stored_layers, index)
            if stored_layer is not None and stored_layer.id in applied_events:
                continue

            layer_values.append(
                NitrogenLayerValues(
                    role=layer_update.role,
                    pass_number=index,
                    source=layer_update.source,
                    kg_per_ha=average,
                )
            )
        return layer_values

    @staticmethod
    def _stored_layer_at_pass(
        stored_layers: list[NitrogenLayerModel], pass_number: int
    ) -> NitrogenLayerModel | None:
        """
        Find the stored layer at a pass number.

        :param stored_layers: (list[NitrogenLayer]) the stored layers.
        :param pass_number: (int) the pass number.
        :return: (NitrogenLayer | None) the layer, or None.
        """
        return next((layer for layer in stored_layers if layer.pass_number == pass_number), None)
