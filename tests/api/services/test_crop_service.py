"""
Crop Service Unit Tests.
"""

import pytest

from src.api.constants import CropOrigin
from src.api.core.repositories import SeasonFarmlandRepository
from src.api.core.schema.crops import CropCreateRequest, CropUpdate
from src.api.services.crop_service import CropService


class TestCropService:
    @pytest.mark.parametrize(
        "name, expected_fruit_type",
        [
            ("Wheat", "WHEAT"),
            ("Oilseed Radish", "OILSEED_RADISH"),
            ("  Sugar-Beet!!  ", "SUGAR_BEET"),
        ],
    )
    def test_derive_fruit_type(self, name, expected_fruit_type):
        """
        Test that a fruit type is derived from a crop name: upper-case, with
        runs of non-alphanumeric characters collapsed to '_' and stripped.
        """
        assert CropService.derive_fruit_type(name) == expected_fruit_type

    async def test_get_crops_returns_a_farms_crops_ordered_by_name(self, db, farm_crops, farm):
        """
        Test that a farm's crops are returned ordered by name.
        """
        crops = await CropService(db).get_crops(farm.id)

        assert [crop.name for crop in crops] == sorted(crop.name for crop in farm_crops)

    async def test_get_crop_by_fruit_type_is_case_insensitive(self, db, farm_crops, farm):
        """
        Test that a crop can be retrieved by its fruit type, ignoring case.
        """
        crop = await CropService(db).get_crop_by_fruit_type(farm.id, "wheat")
        assert crop.fruit_type == "WHEAT"

    async def test_get_crop_by_fruit_type_that_does_not_exist_raises(self, db, farm_crops, farm):
        """
        Test that an unknown fruit type raises a ValueError.
        """
        with pytest.raises(ValueError):
            await CropService(db).get_crop_by_fruit_type(farm.id, "not-a-crop")

    async def test_create_custom_crop(self, db, farm_crops, farm):
        """
        Test creating a custom crop derives its fruit type and sets its origin.
        """
        request = CropCreateRequest(
            name="Sugar Beet",
            yield_per_ha=6000.0,
            seed_liters_per_ha=100.0,
            root_crop=True,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )

        crop = await CropService(db).create_custom_crop(farm.id, request)

        assert crop.fruit_type == "SUGAR_BEET"
        assert crop.origin == CropOrigin.CUSTOM
        assert crop.farm_id == farm.id

    async def test_create_custom_crop_with_a_duplicate_derived_fruit_type_raises(
        self, db, farm_crops, farm
    ):
        """
        Test that creating a custom crop that derives to an existing fruit
        type raises a ValueError.
        """
        request = CropCreateRequest(
            name="wheat",
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )

        with pytest.raises(ValueError):
            await CropService(db).create_custom_crop(farm.id, request)

    async def test_create_custom_crop_with_a_duplicate_name_raises(self, db, farm_crops, farm):
        """
        Test that creating a custom crop named the same as an existing crop,
        case-insensitively, raises a ValueError.
        """
        request = CropCreateRequest(
            name="WHEAT",
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )

        with pytest.raises(ValueError):
            await CropService(db).create_custom_crop(farm.id, request)

    async def test_create_custom_crop_with_a_name_clash_but_different_fruit_type_raises(
        self, db, farm_crops, farm
    ):
        """
        Test that a name clash is still caught even when the derived fruit
        type doesn't clash, e.g. a map crop whose stored fruit type (its own
        canonical key) doesn't match a plain derivation of its name.
        """
        service = CropService(db)
        await service.crop_repository.create(
            farm_id=farm.id,
            fruit_type="CANONICAL_KEY",
            name="Clashing Name",
            origin=CropOrigin.MAP,
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )

        request = CropCreateRequest(
            name="Clashing Name",
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )

        with pytest.raises(ValueError):
            await service.create_custom_crop(farm.id, request)

    async def test_update_crop(self, db, farm_crops, farm):
        """
        Test that a crop's values can be partially updated.
        """
        crop = next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

        updated = await CropService(db).update_crop(crop, CropUpdate(yield_per_ha=9999.0))

        assert updated.yield_per_ha == 9999.0
        assert updated.fruit_type == "WHEAT"

    async def test_update_crop_cover_crop_flag_when_in_use(
        self, db, farm_crops, farm, active_season
    ):
        """
        Test that a crop's 'cover_crop' flag can be changed when the crop is in use on a farmland season.
        """
        crop = next(crop for crop in farm_crops if crop.fruit_type == "OILSEEDRADISH")
        farmland_season = (await SeasonFarmlandRepository(db).get_all_for_season(active_season.id))[
            0
        ]
        await SeasonFarmlandRepository(db).update(farmland_season, cover_crop_id=crop.id)

        updated = await CropService(db).update_crop(crop, CropUpdate(cover_crop=False))

        assert updated.cover_crop is False

    async def test_update_crop_name_clashing_with_another_crop_raises(self, db, farm_crops, farm):
        """
        Test that updating a crop's name to clash with another of the farm's
        crops, case-insensitively, raises a ValueError.
        """
        crop = next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

        with pytest.raises(ValueError):
            await CropService(db).update_crop(crop, CropUpdate(name="barley"))

    async def test_delete_custom_crop(self, db, farm_crops, farm):
        """
        Test that a custom crop with no farmland seasons using it can be deleted.
        """
        request = CropCreateRequest(
            name="Test Crop",
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )
        service = CropService(db)
        crop = await service.create_custom_crop(farm.id, request)

        await service.delete_crop(crop)

        with pytest.raises(ValueError):
            await service.get_crop_by_fruit_type(farm.id, "TEST_CROP")

    async def test_delete_a_map_crop_raises(self, db, farm_crops, farm):
        """
        Test that deleting a map-origin crop raises a ValueError.
        """
        crop = next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")

        with pytest.raises(ValueError):
            await CropService(db).delete_crop(crop)

    async def test_delete_a_crop_in_use_raises(self, db, farm_crops, farm, active_season):
        """
        Test that deleting a custom crop used by a farmland season raises a ValueError.
        """
        request = CropCreateRequest(
            name="Used Crop",
            yield_per_ha=100.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["October"],
        )
        service = CropService(db)
        crop = await service.create_custom_crop(farm.id, request)

        farmland_season = (await SeasonFarmlandRepository(db).get_all_for_season(active_season.id))[
            0
        ]
        await SeasonFarmlandRepository(db).update(farmland_season, crop_id=crop.id)

        with pytest.raises(ValueError):
            await service.delete_crop(crop)

    async def test_delete_a_crop_in_use_as_a_cover_crop_raises(
        self, db, farm_crops, farm, active_season
    ):
        """
        Test that deleting a custom crop used as a farmland season's cover crop raises a ValueError.
        """
        request = CropCreateRequest(
            name="Clover",
            yield_per_ha=0.0,
            seed_liters_per_ha=10.0,
            root_crop=False,
            needs_rolling=False,
            cover_crop=True,
            planted_in=["April"],
            harvested_in=["October"],
        )
        service = CropService(db)
        crop = await service.create_custom_crop(farm.id, request)

        farmland_season = (await SeasonFarmlandRepository(db).get_all_for_season(active_season.id))[
            0
        ]
        await SeasonFarmlandRepository(db).update(farmland_season, cover_crop_id=crop.id)

        with pytest.raises(ValueError):
            await service.delete_crop(crop)
