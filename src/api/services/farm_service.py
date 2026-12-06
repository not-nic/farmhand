"""
Python module containing a farm service for class for creating and managing farms.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from src.api.constants import Difficulty, FarmTypes, SeasonStatus
from src.api.core.db.models import Farm, User
from src.api.core.repositories import (
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.farms import FarmMetricsResponse
from src.api.core.schema.maps.maps import MapFarmlandModel
from src.api.services.data_service import DataApiService
from src.api.utils import possessive


class FarmService:
    """
    Python class for the Farm Service for managing player farms.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.farm_repository = FarmRepository(self.db)
        self.farmland_repository = FarmlandRepository(self.db)
        self.season_repository = SeasonRepository(self.db)
        self.season_farmland_repository = SeasonFarmlandRepository(self.db)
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
        Create a farm, copying in its map's details and farmlands from the data-api.
        :param map_id: The id of the map from the ModHub
        :param farm_type: The type of farm to create (base, pf)
        :param difficulty: The economic difficulty of the Farm (Easy, Medium, Hard)
        :param user: A User object.
        :param name: An optional user-supplied farm name, falls back to an auto-generated one.
        :param description: An optional user-supplied description, falls back to an auto-generated one.
        :returns: The created farm.
        """
        map_obj = await self.data_service.get_map_by_id(map_id)

        if not map_obj:
            raise ValueError("Map not found.")

        farm = Farm(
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
        self.db.add(farm)
        self.db.flush()

        farmlands = self.farmland_repository.bulk_create_snapshot(
            farm_id=farm.id,
            farm_type=farm_type,
            farmlands=[self._map_farmland_to_snapshot(farmland) for farmland in map_obj.farmlands],
        )

        season = self.season_repository.create(
            farm_id=farm.id,
            number=1,
            status=SeasonStatus.ACTIVE,
            started_at=datetime.now(),
        )
        owned_farmland_ids = [farmland.id for farmland in farmlands if farmland.owned]
        if owned_farmland_ids:
            self.season_farmland_repository.bulk_create_cards(season.id, owned_farmland_ids)

        self.db.refresh(farm)
        return farm

    @staticmethod
    def _map_farmland_to_snapshot(farmland: MapFarmlandModel) -> dict:
        """
        Convert a data-api farmland into Farmland attributes.
        :param farmland: the farmland data returned by the data-api.
        :return: a dict of Farmland attributes.
        """
        return {
            "number": farmland.number,
            "size_ha": farmland.size_ha,
            "price_per_ha": farmland.price_per_ha,
            "price_scale": farmland.price_scale,
            "starting": farmland.default,
            "owned": farmland.default,
            "coordinates": farmland.coordinates,
            "soil_types": farmland.soil_types,
            "area_types": farmland.area_types,
        }

    def update_farm(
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

        self.farm_repository.update(farm, **update_data)

    def get_by_id(self, farm_id: UUID) -> Farm | None:
        """
        Get a farm by its ID.
        :param farm_id: the ID of the farm/
        :return: (Farm) Returns a farm object if it exists.
        """
        return self.farm_repository.get_by_id(farm_id)

    def delete_farm(self, farm: Farm) -> None:
        """
        Delete a given farm.
        :param farm: The farm to delete.
        """
        self.farm_repository.delete(farm)

    @staticmethod
    def get_farms(current_user: User) -> list[Farm]:
        """
        Get all farms for a given user.
        :param current_user: A user object.
        :return: A list of farms.
        """
        return current_user.farms

    def get_metrics(self, farm: Farm) -> FarmMetricsResponse:
        """
        Get a farm's farm-wide metrics: owned area/count, total and farmable
        farmland counts, and the current active season's number.
        :param farm: the farm to get metrics for.
        :return: (FarmMetricsResponse) the farm's metrics.
        """
        farmlands = self.farmland_repository.get_all_for_farm(farm.id)
        owned_farmlands = [farmland for farmland in farmlands if farmland.owned]

        return FarmMetricsResponse(
            owned_area_ha=sum(float(farmland.size_ha or 0) for farmland in owned_farmlands),
            owned_farmland_count=len(owned_farmlands),
            total_farmland_count=len(farmlands),
            farmable_farmland_count=sum(1 for farmland in farmlands if farmland.is_farmable),
            active_season_number=farm.active_season.number if farm.active_season else None,
        )
