"""
Crop Service Unit Tests.
"""

import pytest

from src.api.core.repositories import CropRepository
from src.api.services.crop_service import CropService
from tests.utils import crop_data


@pytest.mark.asyncio
class TestCropService:
    async def test_load_crops(self, db, mock_crop_data):
        """
        Test loading the crops into the database and assert the amount in the database
        as the total crops in the drop_data.
        :param db: database fixture
        """

        crop_service = CropService(db)
        crop_repository = CropRepository(db)
        await crop_service.load_crops()
        assert len(crop_repository.all()) == len(crop_data())

    async def test_load_crops_includes_precision_farming_targets(self, db, mock_crop_data):
        """
        Test that a crop's Precision Farming nitrogen_targets/yield_potential
        are persisted when present in the crop data.
        """
        crop_repository = CropRepository(db)
        wheat = crop_repository.get_by_type("Wheat")

        assert wheat.nitrogen_targets == {
            "loamy_sand": 140,
            "sandy_loam": 180,
            "loam": 200,
            "silty_clay": 160,
        }
        assert wheat.yield_potential == {
            "loamy_sand": 0.8,
            "sandy_loam": 1.0,
            "loam": 1.25,
            "silty_clay": 0.9,
        }

    async def test_load_crops_updates_existing_rows(self, db, mock_crop_data):
        """
        Test that re-loading crop data updates existing rows rather than only
        inserting newly-seen ones.
        """
        crop_service = CropService(db)
        crop_repository = CropRepository(db)

        wheat_id_before = crop_repository.get_by_type("Wheat").id
        total_before = len(crop_repository.all())

        await crop_service.load_crops()

        assert len(crop_repository.all()) == total_before
        assert crop_repository.get_by_type("Wheat").id == wheat_id_before
