"""
Unit Tests for the Crop API Routes.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import status

from src.api.core.repositories import FarmlandRepository, FarmRepository
from src.config import settings
from tests.utils import crop_data


@pytest.mark.usefixtures("client", "session")
class TestCropRoutes:
    url = f"{settings.API_V1_STR}/crops"

    @pytest.fixture
    def farm_repository(self, db):
        """Farm Repository Instance fixture."""
        return FarmRepository(db)

    def test_get_crops(self, client, session, mock_crop_data):
        """
        Test that all crops can be retrieved.
        """
        result = client.get(self.url)

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(crop_data())
        assert {crop["type"] for crop in result.json()["crops"]} == {
            crop["type"] for crop in crop_data()
        }

    def test_get_crop_by_type(self, client, session, mock_crop_data):
        """
        Test that a single crop can be retrieved by its type.
        """
        result = client.get(f"{self.url}/Wheat")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["type"] == "Wheat"
        assert result.json()["yield_per_ha"] == 8900
        assert result.json()["nitrogen_targets"]["loam"] == 200
        assert result.json()["yield_potential"]["loam"] == 1.25

    def test_get_crop_by_type_that_does_not_exist_returns_404(
        self, client, session, mock_crop_data
    ):
        """
        Test that an unknown crop type returns a 404.
        """
        result = client.get(f"{self.url}/Not-A-Crop")
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_crop_estimates(self, client, session, mock_crop_data, base_game_farmland):
        """
        Test that crop estimates can be retrieved for an owned farmland.
        """
        result = client.get(
            f"{self.url}/Wheat/estimates", params={"farmland_id": str(base_game_farmland.id)}
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["estimated_yield"]["potential_yield"] > 0
        assert result.json()["estimated_fertilizer_usage"]["fertilizer_costs"] >= 0

    def test_get_crop_estimates_for_a_farmland_that_does_not_exist_returns_404(
        self, client, session, mock_crop_data
    ):
        """
        Test that estimating for a farmland that doesn't exist returns a 404.
        """
        result = client.get(f"{self.url}/Wheat/estimates", params={"farmland_id": str(uuid4())})
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_crop_estimates_for_a_different_users_farmland_returns_403(
        self, client, session, mock_crop_data, farm_repository, db
    ):
        """
        Test that estimating for a farmland belonging to another user's farm
        returns a 403.
        """
        other_farm = farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )
        other_farmland = FarmlandRepository(db).create(
            farm_id=other_farm.id,
            number=1,
            size_ha=Decimal("10.0"),
            price_per_ha=Decimal("1000.00"),
            starting=True,
            owned=True,
        )

        result = client.get(
            f"{self.url}/Wheat/estimates", params={"farmland_id": str(other_farmland.id)}
        )
        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_get_crop_estimates_for_an_unknown_crop_returns_404(
        self, client, session, mock_crop_data, base_game_farmland
    ):
        """
        Test that estimating with an unknown crop type returns a 404.
        """
        result = client.get(
            f"{self.url}/Not-A-Crop/estimates",
            params={"farmland_id": str(base_game_farmland.id)},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND
