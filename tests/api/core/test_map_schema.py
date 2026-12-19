"""
Map Schema Unit Tests.
"""

import pytest
from pydantic import ValidationError

from src.api.core.schema.crops import DefaultCropModel
from src.api.core.schema.maps.maps import MapCropModel, MapFarmlandModel

RAW_CROP = {
    "fruit_type": "WHEAT",
    "name": "Wheat",
    "color": "#d9c04f",
    "yield_liters_per_sqm": 0.89,
    "seed_liters_per_sqm": 0.05,
    "price_per_liter": 0.377,
    "needs_rolling": False,
    "root_crop": True,
    "planted_in": ["September"],
    "harvested_in": ["July"],
}


class TestMapCropModel:
    def test_converts_liters_per_sqm_to_per_ha(self):
        """
        Test that the data-api's litres/sqm values are converted to per-hectare.
        """
        crop = MapCropModel(**RAW_CROP)

        assert crop.yield_per_ha == 8900.0
        assert crop.seed_liters_per_ha == 500.0
        assert crop.fruit_type == "WHEAT"

    def test_converts_seed_rates(self):
        """
        Test that each seed rate level converts liters_per_sqm to liters_per_ha and
        reads the level's yield_potential as yield_factor.
        """
        crop = MapCropModel(
            **RAW_CROP,
            seed_rates={
                "low": {
                    "seeds_per_sqm": 180.0,
                    "liters_per_sqm": 0.01848,
                    "yield_potential": {"loam": 1.0},
                },
                "medium": {"seeds_per_sqm": 300.0, "liters_per_sqm": 0.0308},
                "high": {"seeds_per_sqm": 420.0, "liters_per_sqm": 0.04312},
            },
        )

        assert crop.seed_rates.low.liters_per_ha == 184.8
        assert crop.seed_rates.low.yield_factor.loam == 1.0
        assert crop.seed_rates.medium.yield_factor is None
        assert crop.seed_rates.high.seeds_per_sqm == 420.0
        assert crop.model_dump()["seed_rates"]["low"] == {
            "seeds_per_sqm": 180.0,
            "liters_per_ha": 184.8,
            "yield_factor": {"loam": 1.0},
        }

    def test_seed_rates_missing_a_level_raises(self):
        """
        Test that seed rates without all of low, medium and high fail validation.
        """
        with pytest.raises(ValidationError):
            MapCropModel(
                **RAW_CROP,
                seed_rates={"low": {"seeds_per_sqm": 180.0, "liters_per_sqm": 0.01848}},
            )

    def test_no_seed_rates_is_none(self):
        """
        Test that a crop with no seed rates keeps 'seed_rates' as None.
        """
        assert MapCropModel(**RAW_CROP).seed_rates is None

    def test_default_crop_is_excluded_from_dump(self):
        """
        Test that a default crop's 'default_crop' flag isn't dumped, as Crop has no such column.
        """
        crop = DefaultCropModel(**RAW_CROP, default_crop=True)

        assert crop.default_crop is True
        assert "default_crop" not in crop.model_dump()

    def test_ignores_unknown_fields_still_sent_by_the_data_api(self):
        """
        Test that a payload still containing the retired 'nitrogen_per_kg_ha'
        field (the data-api hasn't been updated yet) still parses, and the
        field isn't kept on the model.
        """
        crop = MapCropModel(**RAW_CROP, nitrogen_per_kg_ha=200.0)

        assert crop.fruit_type == "WHEAT"
        assert not hasattr(crop, "nitrogen_per_kg_ha")


class TestMapFarmlandModel:
    def test_default_is_read_as_starting_and_returned_as_default(self):
        """
        Test that the data-api's 'default' is stored as 'starting', but
        serialized back as 'default' in API responses.
        """
        farmland = MapFarmlandModel(number=1, default=True)

        assert farmland.starting is True
        assert farmland.model_dump()["starting"] is True
        assert farmland.model_dump(by_alias=True)["default"] is True
