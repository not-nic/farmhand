"""
Python module containing a farm service for class for creating and managing farms.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import Difficulty, FarmTypes, SeasonStatus
from src.api.core.db.models import Farm, Season, User
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.farms import FarmMetricsResponse
from src.api.services.data_service import DataApiService
from src.api.utils import possessive


class FarmService:
    """
    Python class for the Farm Service for managing player farms.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.farm_repository = FarmRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.crop_repository = CropRepository(db)
        self.season_repository = SeasonRepository(db)
        self.season_farmland_repository = SeasonFarmlandRepository(db)
        self.data_service = DataApiService()

    async def create_farm(
        self,
        map_id: int,
        farm_type: FarmTypes,
        difficulty: Difficulty,
        user: User,
        name: str | None = None,
        description: str | None = None,
    ) -> Farm:
        """
        Create a farm, copying in its map's farmlands and crops from the data-api.

        :param map_id: (int) the id of the map from the ModHub
        :param farm_type: (FarmTypes) the type of farm to create (base, pf)
        :param difficulty: (Difficulty) the economic difficulty of the farm (easy, medium, hard)
        :param user: (User) the user who will own the farm
        :param name: (str | None) an optional user-supplied farm name, falls back to
            an auto-generated one
        :param description: (str | None) an optional user-supplied description, falls
            back to an auto-generated one
        :return: (Farm) the created farm
        """
        map_obj = await self.data_service.get_map_by_id(map_id)

        if not map_obj:
            raise ValueError("Map not found.")

        farm = await self.farm_repository.add(
            Farm(
                name=name or f"{map_obj.name} Farm",
                description=description
                or f"{possessive(user.username)} new farm on {map_obj.name}-{map_obj.version}",
                map_name=map_obj.name,
                map_id=map_obj.id,
                map_category=map_obj.category,
                map_width=map_obj.width,
                map_height=map_obj.height,
                map_overview_uri=map_obj.asset_uri("overview"),
                map_icon_uri=map_obj.asset_uri("icon"),
                owner_id=user.id,
                farm_type=farm_type,
                difficulty=difficulty,
            )
        )

        farmlands = await self.farmland_repository.create_from_map(
            farm_id=farm.id,
            farm_type=farm_type,
            farmlands=map_obj.farmlands,
        )

        crops = map_obj.crops or await self.data_service.get_crops()
        await self.crop_repository.create_from_map(farm_id=farm.id, crops=crops)

        season = await self.season_repository.add(
            Season(farm_id=farm.id, number=1, status=SeasonStatus.ACTIVE, started_at=datetime.now())
        )
        owned_farmland_ids = [farmland.id for farmland in farmlands if farmland.owned]
        if owned_farmland_ids:
            await self.season_farmland_repository.create_for_farmlands(
                season.id, owned_farmland_ids
            )

        await self.farm_repository.save()
        return farm

    async def update_farm(
        self,
        farm: Farm,
        name: str | None = None,
        description: str | None = None,
        difficulty: Difficulty | None = None,
    ) -> None:
        """
        Update a given farm's name, description, or difficulty.
        :param farm: The farm to update.
        :param name: A new name.
        :param description: A new description.
        :param difficulty: A new difficulty.
        """
        update_data = {}

        if name is not None:
            update_data["name"] = name

        if description is not None:
            update_data["description"] = description

        if difficulty is not None:
            update_data["difficulty"] = difficulty

        if not update_data:
            return

        await self.farm_repository.update(farm, **update_data)

    async def get_by_id(self, farm_id: UUID) -> Farm | None:
        """
        Get a farm by its ID.
        :param farm_id: the ID of the farm/
        :return: (Farm) Returns a farm object if it exists.
        """
        return await self.farm_repository.get_by_id(farm_id)

    async def delete_farm(self, farm: Farm) -> None:
        """
        Delete a given farm.
        :param farm: The farm to delete.
        """
        await self.farm_repository.delete(farm)

    async def get_farms(self, current_user: User) -> list[Farm]:
        """
        Get all farms for a given user.
        :param current_user: A user object.
        :return: A list of farms.
        """
        return await self.farm_repository.get_all_for_owner(current_user.id)

    async def get_metrics(self, farm: Farm) -> FarmMetricsResponse:
        """
        Get a farm's farm-wide metrics: owned area/count, total and field
        farmland counts, and the current active season's number.
        :param farm: the farm to get metrics for.
        :return: (FarmMetricsResponse) the farm's metrics.
        """
        farmlands = await self.farmland_repository.get_all_for_farm(farm.id)
        owned_farmlands = [farmland for farmland in farmlands if farmland.owned]

        return FarmMetricsResponse(
            owned_area_ha=sum(float(farmland.size_ha or 0) for farmland in owned_farmlands),
            owned_farmland_count=len(owned_farmlands),
            total_farmland_count=len(farmlands),
            field_farmland_count=sum(1 for farmland in farmlands if farmland.is_field),
            active_season_number=farm.active_season.number if farm.active_season else None,
        )
