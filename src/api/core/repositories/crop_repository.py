"""
Crop Repository containing crop database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import CropOrigin, DefaultCoverCrops
from src.api.core.db.models.crops import Crop
from src.api.core.repositories import Repository
from src.api.core.schema.maps.maps import MapCropModel


class CropRepository(Repository[Crop]):
    """
    Crop Repository for interaction with the DB
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, Crop)

    async def get_by_id_for_farm(self, farm_id: UUID, crop_id: int) -> Crop | None:
        """
        Get a farm's crop by its id.
        :param farm_id: The id of the farm.
        :param crop_id: The id of the crop.
        :return: The crop, if it exists and belongs to the farm.
        """
        stmt = select(Crop).where(Crop.farm_id == farm_id, Crop.id == crop_id)
        return (await self.db.execute(stmt)).scalars().first()

    async def get_by_fruit_type(self, farm_id: UUID, fruit_type: str) -> Crop | None:
        """
        Get a farm's crop by its fruit type.
        :param farm_id: The id of the farm.
        :param fruit_type: The fruit type, e.g. 'wheat'.
        :return: The crop, if it exists.
        """
        stmt = select(Crop).where(
            Crop.farm_id == farm_id, func.upper(Crop.fruit_type) == fruit_type.upper()
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def get_by_name(self, farm_id: UUID, name: str) -> Crop | None:
        """
        Get a farm's crop by its name.
        :param farm_id: The id of the farm.
        :param name: The crop name.
        :return: The crop, if it exists.
        """
        stmt = select(Crop).where(Crop.farm_id == farm_id, func.lower(Crop.name) == name.lower())
        return (await self.db.execute(stmt)).scalars().first()

    async def get_farm_crops(self, farm_id: UUID) -> list[Crop]:
        """
        Get all of a farm's crops, ordered by name.
        :param farm_id: The id of the farm.
        :return: A list of crops.
        """
        stmt = select(Crop).where(Crop.farm_id == farm_id).order_by(Crop.name)
        return list((await self.db.execute(stmt)).scalars().all())

    async def create_from_map(self, farm_id: UUID, crops: list[MapCropModel]) -> list[Crop]:
        """
        Create a farm's crops from its map (or the data-api's default crops),
        without committing.

        :param farm_id: The id of the farm the crops belong to.
        :param crops: The data-api crops to copy.
        :return: The newly created crop objects.
        """
        created = [
            Crop(
                farm_id=farm_id,
                origin=CropOrigin.MAP,
                cover_crop=crop.fruit_type.upper() in DefaultCoverCrops,
                **crop.model_dump(),
            )
            for crop in crops
        ]
        self.db.add_all(created)
        await self.db.flush()

        return created
