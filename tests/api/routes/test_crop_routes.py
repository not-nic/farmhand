"""
Unit Tests for a Farm's Crop API Routes.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import status

from src.api.constants import CropOrigin
from src.api.core.config import settings
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
)
from tests.conftest import UNIT_TESTING_USER


def _crop_id(farm_crops, fruit_type: str) -> int:
    """util to find a seeded crop's id by its fruit type"""
    return next(crop.id for crop in farm_crops if crop.fruit_type == fruit_type)


@pytest.mark.usefixtures("client", "session")
class TestFarmCropRoutes:
    @staticmethod
    def crop_url(farm_id, crop_id: int | None = None, suffix: str = "") -> str:
        """crop url util method"""
        crop_path = f"/{crop_id}" if crop_id is not None else ""
        return f"{settings.API_V1_STR}/farms/{farm_id}/crops{crop_path}{suffix}"

    @pytest.fixture
    def farm_repository(self, db):
        """Farm Repository Instance fixture."""
        return FarmRepository(db)

    @pytest.fixture
    def season_farmland_repository(self, db):
        """SeasonFarmland Repository Instance fixture."""
        return SeasonFarmlandRepository(db)

    def test_get_crops(self, client, session, farms, farm_crops):
        """
        Test that a farm's crops can be retrieved, ordered by name.
        """
        result = client.get(self.crop_url(farms[0].id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(farm_crops)
        assert [crop["name"] for crop in result.json()["crops"]] == sorted(
            crop.name for crop in farm_crops
        )

    def test_get_crop_includes_difficulty_adjusted_sell_price(
        self, client, session, farms, farm_crops
    ):
        """
        Test that a crop's sell price is its price multiplied by the farm's difficulty.
        """
        wheat = next(crop for crop in farm_crops if crop.fruit_type == "WHEAT")
        result = client.get(self.crop_url(farms[0].id, wheat.id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["sell_price_per_liter"] == pytest.approx(
            wheat.price_per_liter * farms[0].difficulty.multiplier
        )

    async def test_get_crops_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository
    ):
        """
        Test that getting crops for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.get(self.crop_url(other_farm.id))

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    def test_get_crop_by_id(self, client, session, farms, farm_crops):
        """
        Test that a single crop can be retrieved by its id.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(self.crop_url(farms[0].id, wheat_id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["fruit_type"] == "WHEAT"
        assert result.json()["yield_per_ha"] == 8900.0

    def test_get_crop_that_does_not_exist_returns_404(self, client, session, farms, farm_crops):
        """
        Test that an unknown crop id returns a 404.
        """
        result = client.get(self.crop_url(farms[0].id, 999999))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_a_crop_belonging_to_a_different_farm_returns_404(
        self, client, session, farms, farm_crops
    ):
        """
        Test that a crop id belonging to a different farm returns a 404,
        even though the farm itself is owned by the current user.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(self.crop_url(farms[1].id, wheat_id))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_create_custom_crop(self, client, session, farms, farm_crops):
        """
        Test creating a custom crop derives its fruit type and name/origin are set.
        """
        payload = {
            "name": "Sugar Beet",
            "yield_per_ha": 6000.0,
            "seed_liters_per_ha": 100.0,
            "root_crop": True,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["fruit_type"] == "SUGAR_BEET"
        assert result.json()["name"] == "Sugar Beet"
        assert result.json()["origin"] == "custom"

    def test_create_custom_crop_with_a_duplicate_name_returns_409(
        self, client, session, farms, farm_crops
    ):
        """
        Test that creating a custom crop named the same as an existing crop
        (case-insensitively) returns a 409.
        """
        payload = {
            "name": "wheat",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_create_custom_crop_with_an_invalid_month_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that an invalid month name in 'planted_in' returns a 422.
        """
        payload = {
            "name": "Bad Crop",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["Not A Month"],
            "harvested_in": ["October"],
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_custom_crop_with_an_invalid_color_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that an invalid hex colour returns a 422.
        """
        payload = {
            "name": "Bad Crop",
            "color": "not-a-colour",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_custom_crop_with_an_invalid_soil_type_key_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that an unknown soil type key in 'nitrogen_targets' returns a 422.
        """
        payload = {
            "name": "Bad Crop",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
            "nitrogen_targets": {"not-a-soil": 100.0},
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_custom_crop_with_seed_rates(self, client, session, farms, farm_crops):
        """
        Test creating a custom crop with valid seed rates.
        """
        payload = {
            "name": "Sugar Beet",
            "yield_per_ha": 6000.0,
            "seed_liters_per_ha": 100.0,
            "root_crop": True,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
            "seed_rates": {
                "low": {"seeds_per_sqm": 8.0, "liters_per_ha": 302.2},
                "medium": {"seeds_per_sqm": 9.0, "liters_per_ha": 34.0},
                "high": {
                    "seeds_per_sqm": 10.0,
                    "liters_per_ha": 37.77,
                    "yield_factor": {"loam": 1.0},
                },
            },
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["seed_rates"]["high"]["yield_factor"] == {"loam": 1.0}

    def test_create_custom_crop_with_a_missing_seed_rate_level_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that seed rates missing a level (e.g. no 'high') return a 422.
        """
        payload = {
            "name": "Bad Crop",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
            "seed_rates": {
                "low": {"seeds_per_sqm": 8.0, "liters_per_ha": 30.0},
                "medium": {"seeds_per_sqm": 9.0, "liters_per_ha": 30.0},
            },
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_custom_crop_with_a_negative_seed_rate_value_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that a negative value within a seed rate level returns a 422.
        """
        payload = {
            "name": "Bad Crop",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
            "seed_rates": {
                "low": {"seeds_per_sqm": -8.0, "liters_per_ha": 30.0},
                "medium": {"seeds_per_sqm": 9.0, "liters_per_ha": 30.0},
                "high": {"seeds_per_sqm": 10.0, "liters_per_ha": 30.0},
            },
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_custom_crop_with_an_invalid_seed_rate_soil_type_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that an unknown soil type key in a seed rate level's
        'yield_factor' returns a 422.
        """
        payload = {
            "name": "Bad Crop",
            "yield_per_ha": 100.0,
            "seed_liters_per_ha": 10.0,
            "root_crop": False,
            "needs_rolling": False,
            "planted_in": ["April"],
            "harvested_in": ["October"],
            "seed_rates": {
                "low": {
                    "seeds_per_sqm": 8.0,
                    "liters_per_ha": 30.0,
                    "yield_factor": {"not-a-soil": 1.0},
                },
                "medium": {"seeds_per_sqm": 9.0, "liters_per_ha": 30.0},
                "high": {"seeds_per_sqm": 10.0, "liters_per_ha": 30.0},
            },
        }

        result = client.post(self.crop_url(farms[0].id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_update_crop(self, client, session, farms, farm_crops):
        """
        Test updating a crop's values.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(self.crop_url(farms[0].id, wheat_id), json={"yield_per_ha": 9999.0})

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["yield_per_ha"] == 9999.0
        assert result.json()["fruit_type"] == "WHEAT"

    def test_hide_and_show_a_crop(self, client, session, farms, farm_crops):
        """
        Test a crop can be hidden and shown again, and stays in the farm's crop list.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")
        url = self.crop_url(farms[0].id, wheat_id)

        assert client.patch(url, json={"hidden": True}).json()["hidden"] is True
        listed = client.get(self.crop_url(farms[0].id)).json()["crops"]
        assert next(c for c in listed if c["id"] == wheat_id)["hidden"] is True

        assert client.patch(url, json={"hidden": False}).json()["hidden"] is False

    def test_update_crop_with_an_invalid_month_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that an invalid month name in an update returns a 422.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(
            self.crop_url(farms[0].id, wheat_id), json={"planted_in": ["Not A Month"]}
        )
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_update_crop_with_valid_seed_rates(self, client, session, farms, farm_crops):
        """
        Test that a crop's seed rates can be updated.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(
            self.crop_url(farms[0].id, wheat_id),
            json={
                "seed_rates": {
                    "low": {"seeds_per_sqm": 180.0, "liters_per_ha": 184.8},
                    "medium": {"seeds_per_sqm": 300.0, "liters_per_ha": 308.0},
                    "high": {"seeds_per_sqm": 420.0, "liters_per_ha": 431.2},
                }
            },
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["seed_rates"]["medium"]["seeds_per_sqm"] == 300.0

    def test_update_crop_with_an_incomplete_seed_rates_returns_422(
        self, client, session, farms, farm_crops
    ):
        """
        Test that updating seed rates with a missing level returns a 422.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(
            self.crop_url(farms[0].id, wheat_id),
            json={"seed_rates": {"low": {"seeds_per_sqm": 180.0, "liters_per_ha": 30.0}}},
        )
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_update_crop_name_clashing_with_another_crop_returns_409(
        self, client, session, farms, farm_crops
    ):
        """
        Test that updating a crop's name to clash with another returns a 409.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(self.crop_url(farms[0].id, wheat_id), json={"name": "barley"})
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_update_crop_cannot_change_fruit_type(self, client, session, farms, farm_crops):
        """
        Test that 'fruit_type' is rejected as an update field.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(self.crop_url(farms[0].id, wheat_id), json={"fruit_type": "BARLEY"})
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_update_a_crop_belonging_to_a_different_farm_returns_404(
        self, client, session, farms, farm_crops
    ):
        """
        Test that updating a crop id belonging to a different farm returns a 404.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.patch(self.crop_url(farms[1].id, wheat_id), json={"yield_per_ha": 1.0})
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_custom_crop(self, client, session, farms, farm_crops):
        """
        Test that a custom crop with no farmland seasons using it can be deleted.
        """
        create_result = client.post(
            self.crop_url(farms[0].id),
            json={
                "name": "Test Crop",
                "yield_per_ha": 100.0,
                "seed_liters_per_ha": 10.0,
                "root_crop": False,
                "needs_rolling": False,
                "planted_in": ["April"],
                "harvested_in": ["October"],
            },
        )
        crop_id = create_result.json()["id"]

        result = client.delete(self.crop_url(farms[0].id, crop_id))
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.crop_url(farms[0].id, crop_id))
        assert get_result.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_a_map_crop_returns_409(self, client, session, farms, farm_crops):
        """
        Test that deleting a map-origin crop returns a 409.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.delete(self.crop_url(farms[0].id, wheat_id))
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_delete_a_crop_in_use_returns_409(
        self, client, session, farms, active_season, farm_crops, season_farmland_repository
    ):
        """
        Test that deleting a custom crop used by a farmland season returns a 409.
        """
        create_result = client.post(
            self.crop_url(farms[0].id),
            json={
                "name": "Used Crop",
                "yield_per_ha": 100.0,
                "seed_liters_per_ha": 10.0,
                "root_crop": False,
                "needs_rolling": False,
                "planted_in": ["April"],
                "harvested_in": ["October"],
            },
        )
        crop_id = create_result.json()["id"]
        fruit_type = create_result.json()["fruit_type"]

        client.put(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}/farmlands/1",
            json={"crop": fruit_type},
        )

        result = client.delete(self.crop_url(farms[0].id, crop_id))
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_delete_a_crop_in_use_as_a_cover_crop_returns_409(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that deleting a custom crop used by a farmland season as its cover crop returns a 409.
        """
        create_result = client.post(
            self.crop_url(farms[0].id),
            json={
                "name": "Clover",
                "yield_per_ha": 0.0,
                "seed_liters_per_ha": 10.0,
                "root_crop": False,
                "needs_rolling": False,
                "cover_crop": True,
                "planted_in": ["April"],
                "harvested_in": ["October"],
            },
        )
        crop_id = create_result.json()["id"]
        fruit_type = create_result.json()["fruit_type"]

        client.put(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}/farmlands/1",
            json={"cover_crop": fruit_type},
        )

        result = client.delete(self.crop_url(farms[0].id, crop_id))
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_delete_a_crop_belonging_to_a_different_farm_returns_404(
        self, client, session, farms, farm_crops
    ):
        """
        Test that deleting a crop id belonging to a different farm returns a 404.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.delete(self.crop_url(farms[1].id, wheat_id))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_crop_estimates(self, client, session, farms, farm_crops, base_game_farmland):
        """
        Test that crop estimates can be retrieved for one of the farm's
        farmlands, resolved by number.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(
            self.crop_url(farms[0].id, wheat_id, "/estimates"),
            params={"farmland_number": base_game_farmland.number},
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["estimated_yield"]["potential_yield"] > 0
        assert result.json()["estimated_fertilizer_usage"]["fertilizer_costs"] >= 0

    def test_get_crop_estimates_yield_drops_when_plow_is_outstanding_and_recovers_once_plowed(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the estimated yield for a farmland drops by the plow
        bonus when the active season's farmland season has the plow flag outstanding
        (the previous season's crop was a root crop, with no plowed event
        recorded yet), and recovers once a plowed event is recorded.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")
        farmland_season_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}/farmlands/1"
        )
        client.put(farmland_season_url, json={"crop": "WHEAT"})

        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")
        next_number = created.json()["number"]
        start_result = client.post(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{next_number}/start"
        )
        assert start_result.status_code == status.HTTP_204_NO_CONTENT
        client.put(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{next_number}/farmlands/1",
            json={"crop": "WHEAT"},
        )

        estimates_url = self.crop_url(farms[0].id, wheat_id, "/estimates")
        with_plow_outstanding = client.get(estimates_url, params={"farmland_number": 1}).json()[
            "estimated_yield"
        ]["potential_yield"]

        events_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{next_number}/farmlands/1/events"
        )
        plowed_result = client.post(events_url, json={"kind": "plowed"})
        assert plowed_result.status_code == status.HTTP_201_CREATED

        after_plowing = client.get(estimates_url, params={"farmland_number": 1}).json()[
            "estimated_yield"
        ]["potential_yield"]

        assert with_plow_outstanding < after_plowing

    def test_get_crop_estimates_uses_the_requested_seasons_outstanding_work(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the yield is lower for a planned season when it needs plowing and the active one doesn't.
        """
        seasons_url = f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons"
        client.put(
            f"{seasons_url}/{active_season.number}/farmlands/1",
            json={"crop": "WHEAT", "crop_status": "harvested"},
        )
        planned_number = client.post(seasons_url).json()["number"]
        client.put(f"{seasons_url}/{planned_number}/farmlands/1", json={"crop": "WHEAT"})
        estimates_url = self.crop_url(farms[0].id, _crop_id(farm_crops, "WHEAT"), "/estimates")

        active, planned = (
            client.get(estimates_url, params={"farmland_number": 1, "season_number": number}).json()
            for number in (active_season.number, planned_number)
        )

        assert (
            planned["estimated_yield"]["potential_yield"]
            < active["estimated_yield"]["potential_yield"]
        )

    def test_get_crop_estimates_for_a_season_that_does_not_exist_returns_404(
        self, client, session, farms, farm_crops, base_game_farmland
    ):
        """
        Test that estimating for a season that doesn't exist on this farm returns a 404.
        """
        result = client.get(
            self.crop_url(farms[0].id, _crop_id(farm_crops, "WHEAT"), "/estimates"),
            params={"farmland_number": 1, "season_number": 99},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_get_crop_estimates_target_nitrogen_for_a_mixed_soil_farmland(
        self, client, session, db, farms
    ):
        """
        Test that a Precision Farming farmland's target nitrogen average
        and range match a hand calculation for a #189-style soil split
        (15.11% sandy_loam, 69.23% loam, 15.67% silty_clay) and wheat
        targets of 180/200/160 kg/ha: every zone is above the 5% minor
        zone threshold, so the range spans all three targets, and the
        average is the soil-weighted mean (~190.7, rounds to 191).
        """
        crop_repository = CropRepository(db)
        farmland_repository = FarmlandRepository(db)

        crop = await crop_repository.create(
            farm_id=farms[1].id,
            fruit_type="WHEAT",
            name="Wheat",
            origin=CropOrigin.MAP,
            yield_per_ha=8900.0,
            seed_liters_per_ha=500.0,
            root_crop=True,
            needs_rolling=False,
            planted_in=["September"],
            harvested_in=["July"],
            nitrogen_targets={"sandy_loam": 180.0, "loam": 200.0, "silty_clay": 160.0},
        )
        farmland = await farmland_repository.create(
            farm_id=farms[1].id,
            number=189,
            size_ha=Decimal("23.22"),
            owned=True,
            soil_types={"sandy_loam": 15.11, "loam": 69.23, "silty_clay": 15.67},
        )

        result = client.get(
            self.crop_url(farms[1].id, crop.id, "/estimates"),
            params={"farmland_number": farmland.number},
        )

        assert result.status_code == status.HTTP_200_OK
        target_nitrogen = result.json()["target_nitrogen"]
        assert target_nitrogen["average_kg_ha"] == pytest.approx(190.73, abs=0.1)
        assert target_nitrogen["range"] == {"min": 160.0, "max": 200.0}

    def test_get_crop_estimates_for_a_farmland_that_does_not_exist_returns_404(
        self, client, session, farms, farm_crops
    ):
        """
        Test that estimating for a farmland number that doesn't exist on
        this farm returns a 404.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(
            self.crop_url(farms[0].id, wheat_id, "/estimates"),
            params={"farmland_number": 999999},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_get_crop_estimates_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository, farms, farm_crops
    ):
        """
        Test that estimating on a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(
            self.crop_url(other_farm.id, wheat_id, "/estimates"), params={"farmland_number": 1}
        )
        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_get_crop_estimates_for_a_crop_belonging_to_a_different_farm_returns_404(
        self, client, session, farms, farm_crops, base_game_farmland
    ):
        """
        Test that estimating with a crop id belonging to a different farm returns a 404.
        """
        wheat_id = _crop_id(farm_crops, "WHEAT")

        result = client.get(
            self.crop_url(farms[1].id, wheat_id, "/estimates"),
            params={"farmland_number": 1},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND
