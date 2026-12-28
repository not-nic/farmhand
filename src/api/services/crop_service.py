"""
Crop Service Module for managing a farm's crops.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import CropOrigin
from src.api.core.db.models.crops import Crop
from src.api.core.repositories import CropRepository, SeasonFarmlandRepository
from src.api.core.schema.crops import CropCreateRequest, CropUpdate


class CropService:
    """
    Service for reading and managing a farm's crops.
    """

    def __init__(self, db: AsyncSession):
        self.crop_repository = CropRepository(db)
        self.season_farmland_repository = SeasonFarmlandRepository(db)

    async def get_crops(self, farm_id: UUID) -> list[Crop]:
        """
        Get all of a farm's crops, ordered by name.
        :param farm_id: The id of the farm.
        :return: A list of crops.
        """
        return await self.crop_repository.get_farm_crops(farm_id)

    async def get_crop_by_id(self, farm_id: UUID, crop_id: int) -> Crop:
        """
        Get a farm's crop by its id.
        :param farm_id: the id of the farm.
        :param crop_id: The id of the crop.
        :return: The crop.
        :raises: ValueError if the crop doesn't exist, or belongs to a different farm.
        """
        crop = await self.crop_repository.get_by_id_for_farm(farm_id, crop_id)

        if not crop:
            raise ValueError(f"Crop '{crop_id}' not found.")

        return crop

    async def get_crop_by_fruit_type(self, farm_id: UUID, fruit_type: str) -> Crop:
        """
        Get a farm's crop by its fruit type.
        :param farm_id: The id of the farm.
        :param fruit_type: The fruit type to get, e.g. 'wheat'.
        :return: The crop.
        :raises: ValueError if the crop doesn't exist.
        """
        crop = await self.crop_repository.get_by_fruit_type(farm_id, fruit_type)

        if not crop:
            raise ValueError(f"Crop '{fruit_type}' not found.")

        return crop

    async def create_custom_crop(self, farm_id: UUID, request: CropCreateRequest) -> Crop:
        """
        Create a custom crop for a farm.
        :param farm_id: The id of the farm.
        :param request: The creation request.
        :return: The created crop.
        :raises: ValueError if the farm already has a crop with the derived
            fruit type, or named the same, case-insensitively.
        """
        fruit_type = self.derive_fruit_type(request.name)

        if await self.crop_repository.get_by_fruit_type(farm_id, fruit_type):
            raise ValueError(f"Crop '{fruit_type}' already exists.")

        if await self.crop_repository.get_by_name(farm_id, request.name):
            raise ValueError(f"Crop named '{request.name}' already exists.")

        return await self.crop_repository.create(
            farm_id=farm_id,
            fruit_type=fruit_type,
            origin=CropOrigin.CUSTOM,
            **request.model_dump(),
        )

    async def update_crop(self, crop: Crop, update: CropUpdate) -> Crop:
        """
        Partially update a crop's values. 'Fruit_type' and 'origin' can't be changed.
        :param crop: The crop to update.
        :param update: The update request.
        :return: The updated crop.
        :raises: ValueError if the new name clashes with another of the farm's crops.
        """
        update_data = update.model_dump(exclude_unset=True)

        new_name = update_data.get("name")
        if new_name and new_name.lower() != crop.name.lower():
            existing = await self.crop_repository.get_by_name(crop.farm_id, new_name)
            if existing and existing.id != crop.id:
                raise ValueError(f"Crop named '{new_name}' already exists.")

        return await self.crop_repository.update(crop, **update_data)

    async def delete_crop(self, crop: Crop) -> None:
        """
        Delete a custom crop.
        :param crop: The crop to delete.
        :raises: ValueError if the crop isn't custom, or a farmland season uses it.
        """
        if crop.origin != CropOrigin.CUSTOM:
            raise ValueError(f"Crop '{crop.fruit_type}' is not a custom crop and can't be deleted.")

        if await self.season_farmland_repository.count_for_crop(crop.id) > 0:
            raise ValueError(f"Crop '{crop.fruit_type}' is in use and can't be deleted.")

        await self.crop_repository.delete(crop)

    @staticmethod
    def derive_fruit_type(name: str) -> str:
        """
        Derive a fruit type from a crop name, e.g. 'Oilseed Radish' -> 'OILSEED_RADISH'.
        :param name: The crop name.
        :return: The fruit type.
        """
        words = "".join(char if char.isalnum() else " " for char in name.upper()).split()
        return "_".join(words)
