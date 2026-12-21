"""
Crop Repository unit tests.
"""

import pytest

from src.api.core.repositories import CropRepository
from src.api.core.schema.maps.maps import MapCropModel


@pytest.mark.usefixtures("db", "unit_test_user")
class TestCropRepository:
    async def test_create_from_map_flags_default_cover_crops(self, db, farm):
        """
        Test that a crop whose fruit type is a default cover crop (Oilseed
        Radish) is flagged 'cover_crop', while an ordinary crop isn't.

        :param db: (Session) database session fixture.
        :param farm: (Farm) farm fixture.
        """
        crop_repository = CropRepository(db)
        crops = await crop_repository.create_from_map(
            farm_id=farm.id,
            crops=[
                MapCropModel(
                    fruit_type="WHEAT",
                    name="Wheat",
                    yield_liters_per_sqm=0.89,
                    seed_liters_per_sqm=0.05,
                    root_crop=True,
                    needs_rolling=False,
                    planted_in=["September"],
                    harvested_in=["July"],
                ),
                MapCropModel(
                    fruit_type="oilseedRadish".upper(),
                    name="Oilseed Radish",
                    yield_liters_per_sqm=0,
                    seed_liters_per_sqm=0.03,
                    root_crop=False,
                    needs_rolling=False,
                    planted_in=["March"],
                    harvested_in=["March"],
                ),
            ],
        )
        await crop_repository.save()

        wheat = next(crop for crop in crops if crop.fruit_type == "WHEAT")
        oilseed_radish = next(crop for crop in crops if crop.fruit_type == "OILSEEDRADISH")

        assert wheat.cover_crop is False
        assert oilseed_radish.cover_crop is True
