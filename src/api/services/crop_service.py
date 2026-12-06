"""
Crop Service Module for managing crop reference data.
"""

import json
import os.path

from sqlalchemy.orm import Session

from src.api.core.db.models.crops import Crop
from src.api.core.logger import logger
from src.api.core.repositories import CropRepository
from src.api.core.schema.crops import CropModel


class CropService:
    """
    Crop Service:

    This service is responsible for managing crop reference data (yield, seed,
    nitrogen, price, growth and planting windows), including its initialisation
    during the application's startup.
    """

    def __init__(self, db: Session):
        self.crop_repository = CropRepository(db)

    async def load_crops(self, crop_data: dict = None) -> None:
        """
        Load crop information into the database on application start up or
        overwrite it with different crop data later.
        :param crop_data: crop data such as yield, growth_duration etc.
        """
        crop_data = crop_data or self._load_crop_data_from_fixture()

        for crop in crop_data:
            crop_data = CropModel(**crop)
            crop_dict = crop_data.model_dump()

            existing_crop = self.crop_repository.get_by_type(type=crop_data.type)

            if existing_crop:
                self.crop_repository.update(existing_crop, **crop_dict)
            else:
                logger.info(f"[Crop Service]: Creating new crop '{crop_data.type}'")
                self.crop_repository.create(**crop_dict)

        logger.info(
            "[Crop Service]: All Crops created, updated values successfully if any changed."
        )

    async def get_crop_by_type(self, crop_type: str) -> Crop | None:
        """
        Get a crop by its crop_type e.g. wheat, barley, etc.
        :param crop_type: the crop type to get
        :return: the crop if it exists.
        """
        crop = self.crop_repository.get_by_type(type=crop_type)

        if not crop:
            logger.info(f"[Crop Service]: Invalid crop: '{crop_type}' not found")
            raise ValueError(f"Invalid crop: '{crop_type}' not found")
        return crop

    async def get_crop_details(self, crop_id: int) -> Crop | None:
        """
        Get all the details for a 'Crop' i.e.
        :param crop_id: the id of the crop to get
        :return:
        """
        crop = self.crop_repository.get_by_id(crop_id)

        if not crop:
            logger.info(f"[Crop Service]: Invalid crop: '{crop_id}' not found")
            raise ValueError(f"Invalid crop: '{crop_id}' not found")
        return crop

    @staticmethod
    def _load_crop_data_from_fixture() -> dict:
        """
        util function to load the crop data from the fixture
        crop_data.json.
        :return: the default JSON crop data
        """
        filepath = os.path.join("src", "api", "fixtures", "resources", "crop_data.json")
        logger.info(f"[Crop Service]: Loading crop data from path: {filepath}")
        with open(filepath) as file:
            return json.load(file)
