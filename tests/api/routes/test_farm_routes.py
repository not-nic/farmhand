"""
Unit Tests for the Farm API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import CropOrigin, FarmTypes, SeasonStatus
from src.api.core.config import settings
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
    TaskBoardRepository,
)
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from tests.conftest import UNIT_TESTING_USER


@pytest.mark.usefixtures("client", "session")
class TestFarmRoutes:
    url = f"{settings.API_V1_STR}/farms"

    @pytest.fixture
    def farm_repository(self, db):
        """
        Farm Repository Instance fixture.
        :param db: Database session fixture.
        :return: Farm repository instance.
        """
        return FarmRepository(db)

    @pytest.fixture
    def farmland_repository(self, db):
        """
        Farmland Repository Instance fixture.
        :param db: Database session fixture.
        :return: Farmland repository instance.
        """
        return FarmlandRepository(db)

    @pytest.fixture
    def crop_repository(self, db):
        """
        Crop Repository Instance fixture.
        :param db: Database session fixture.
        :return: Crop repository instance.
        """
        return CropRepository(db)

    @pytest.fixture
    def season_repository(self, db):
        """
        Season Repository Instance fixture.
        :param db: Database session fixture.
        :return: Season repository instance.
        """
        return SeasonRepository(db)

    @pytest.fixture
    def season_farmland_repository(self, db):
        """
        SeasonFarmland Repository Instance fixture.
        :param db: Database session fixture.
        :return: SeasonFarmland repository instance.
        """
        return SeasonFarmlandRepository(db)

    def test_get_multiple_farms(self, client, session, farms):
        """
        Test that multiple created farms can be retrieved from the 'GET' endpoint.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        """

        result = client.get(self.url)

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(farms)

        for expected_farm, farm_data in zip(farms, result.json()["farms"], strict=True):
            assert farm_data["name"] == expected_farm.name
            assert farm_data["description"] == expected_farm.description
            assert farm_data["map_name"] == expected_farm.map_name
            assert farm_data["created_at"] is not None

    def test_get_farm(self, client, session, farms):
        """
        Test that a single farm record can be retrieved from the 'GET' endpoint.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        """

        expected_farm = farms[0]

        result = client.get(f"{self.url}/{expected_farm.id}")
        result_json = result.json()

        assert result.status_code == status.HTTP_200_OK

        assert result_json["name"] == expected_farm.name
        assert result_json["description"] == expected_farm.description
        assert result_json["map_name"] == expected_farm.map_name
        assert result_json["created_at"] is not None

    def test_get_farm_that_does_not_exist(self, client, session):
        """
        Test that when requesting a farm that doesn't exist, it returns a 404.
        :param client: FastAPI test client
        :param session: the user's session
        """

        result = client.get(f"{self.url}/f5a22bb2-d768-4cbd-a684-4826670d452f")

        assert result.status_code == status.HTTP_404_NOT_FOUND
        assert result.json() == {"detail": "Farm not found."}

    async def test_get_farm_for_a_different_user(self, client, session, farm_repository):
        """
        Test that when getting a farm for a different user, it returns a 403 forbidden error.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm_repository: farm repository fixture.
        """
        farm = await farm_repository.create(
            name="farm 1", description="description 1", map_name="map 1", owner_id=uuid4()
        )

        result = client.get(f"{self.url}/{farm.id}")

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    async def test_create_farm_by_map_id_copies_the_map_and_its_farmlands(
        self,
        client,
        session,
        mock_map_response,
        unit_test_user,
        farm_repository,
        farmland_repository,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test creating a farm by a map_id copies the map (size, assets,
        category) and every one of its farmlands, with 'default' farmlands starting owned.
        :param client: FastAPI test client
        :param session: the user's session
        :param mock_map_response: fixture mocking the data-api map response
        :param farm_repository: farm repository fixture.
        :param farmland_repository: farmland repository fixture.
        """
        _, mock_response = mock_map_response
        payload = {"map_id": 123456}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        result_json = result.json()
        expected_farm = await farm_repository.get_by_id(UUID(result_json["id"]))

        assert expected_farm.map_name == "custom-map-1"
        assert expected_farm.map_id == 123456
        assert expected_farm.name == "custom-map-1 Farm"
        assert expected_farm.difficulty == "medium"
        assert expected_farm.farm_type == "base"
        assert (
            expected_farm.description
            == f"{unit_test_user.username}'s new farm on custom-map-1-1.0.0.0"
        )

        assert expected_farm.map_category == "European Maps"
        assert expected_farm.map_width == 2048
        assert expected_farm.map_height == 2048
        assert expected_farm.map_overview_uri == "s3://farmhand/custom-map-1/overview.png"
        assert expected_farm.map_icon_uri == "s3://farmhand/custom-map-1/icon.png"

        farmlands = await farmland_repository.get_all_for_farm(expected_farm.id)
        assert len(farmlands) == len(mock_response["farmlands"])

        for farmland, expected in zip(
            sorted(farmlands, key=lambda f: f.number), mock_response["farmlands"], strict=True
        ):
            assert farmland.number == expected["number"]
            assert farmland.starting == expected["default"]
            assert farmland.owned == expected["default"]
            assert float(farmland.size_ha) == expected["size_ha"]
            assert farmland.coordinates == expected["coordinates"]
            assert farmland.soil_types == expected["soil_types"]
            assert farmland.soil_zones == expected.get("soil_zones")
            # a base game farm creates a base_game_state subrow for every farmland.
            assert farmland.base_game_state is not None

        # Season 1 is created active, with farmland seasons only for starting/owned farmlands.
        season = await season_repository.get_by_number(expected_farm.id, 1)
        assert season.status == SeasonStatus.ACTIVE
        assert season.started_at is not None

        farmland_seasons = await season_farmland_repository.get_all_for_season(season.id)
        expected_owned_numbers = {
            farmland["number"] for farmland in mock_response["farmlands"] if farmland["default"]
        }
        assert {
            farmland_season.farmland.number for farmland_season in farmland_seasons
        } == expected_owned_numbers

    async def test_create_farm_copies_the_maps_crops_converting_units(
        self, client, session, mock_map_response, farm_repository, crop_repository
    ):
        """
        Test creating a farm copies the map's resolved crops with
        'origin=map', converting raw game units (litres/sqm) to per-hectare
        values: yield_liters_per_sqm 0.89 -> yield_per_ha 8900.0,
        seed_liters_per_sqm 0.05 -> seed_liters_per_ha 500.0.
        """
        _, mock_response = mock_map_response
        payload = {"map_id": 123456}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        farm_id = UUID(result.json()["id"])
        crops = await crop_repository.get_farm_crops(farm_id)

        assert {crop.fruit_type for crop in crops} == {
            crop["fruit_type"] for crop in mock_response["crops"]
        }
        assert all(crop.origin == CropOrigin.MAP for crop in crops)

        wheat = next(crop for crop in crops if crop.fruit_type == "WHEAT")
        assert wheat.yield_per_ha == 8900.0
        assert wheat.seed_liters_per_ha == 500.0
        assert wheat.color == "#d9c04f"
        assert wheat.root_crop is True

    async def test_create_farm_falls_back_to_default_crops_when_map_has_none(
        self, client, session, mock_map_response_without_crops, crop_repository
    ):
        """
        Test that when a map has no resolved crops, the farm falls back to
        all of the data-api's default crops, including crops the game adds to every map.
        """
        _, mock_response = mock_map_response_without_crops
        payload = {"map_id": mock_response["id"]}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        farm_id = UUID(result.json()["id"])
        crops = await crop_repository.get_farm_crops(farm_id)

        assert {crop.fruit_type for crop in crops} == {"WHEAT", "ONION"}
        assert {crop.origin for crop in crops} == {CropOrigin.MAP}

    async def test_create_farm_leaves_no_farm_row_when_a_step_fails(
        self, client, session, mock_map_response, mocker, farm_repository
    ):
        """
        Test that no farm row is left behind when a step partway through farm
        creation (copying the map's crops) fails.
        :param client: FastAPI test client
        :param session: the user's session
        :param mock_map_response: fixture mocking the data-api map response
        :param mocker: pytest-mock fixture
        :param farm_repository: farm repository fixture.
        """
        mocker.patch(
            "src.api.services.farm_service.CropRepository.create_from_map",
            side_effect=RuntimeError("data-api unavailable"),
        )

        farms_before = len(await farm_repository.all())
        payload = {"map_id": 123456}

        with pytest.raises(RuntimeError):
            client.post(self.url, json=payload)

        assert len(await farm_repository.all()) == farms_before

    async def test_create_farm_has_no_boards(self, client, session, mock_map_response, db):
        """
        Test that a newly created farm has no boards: board templates/layouts
        live in the frontend, not the backend.
        """
        payload = {"map_id": 123456}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        farm_id = UUID(result.json()["id"])
        assert await TaskBoardRepository(db).get_all_for_farm(farm_id) == []

    async def test_create_farm_with_custom_name_and_description(
        self, client, session, mock_map_response, farm_repository
    ):
        """
        Test that a custom name and description can be provided when creating a farm,
        overriding the auto-generated fallback values.
        :param client: FastAPI test client
        :param session: the user's session
        :param mock_map_response: fixture mocking the data-api map response
        :param farm_repository: farm repository fixture.
        """
        payload = {
            "map_id": 123456,
            "name": "My Lovely Farm",
            "description": "A farm I made up.",
        }

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        result_json = result.json()
        expected_farm = await farm_repository.get_by_id(UUID(result_json["id"]))

        assert expected_farm.name == "My Lovely Farm"
        assert expected_farm.description == "A farm I made up."

    async def test_create_precision_farming_farm_creates_no_work_state(
        self, client, session, mock_map_response, farm_repository, farmland_repository
    ):
        """
        Test that creating a precision farming farm doesn't create a
        base_game_state subrow for its imported farmlands.
        :param client: FastAPI test client
        :param session: the user's session
        :param mock_map_response: fixture mocking the data-api map response
        :param farm_repository: farm repository fixture.
        :param farmland_repository: farmland repository fixture.
        """
        payload = {"map_id": 123456, "farm_type": FarmTypes.PRECISION_FARMING}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_201_CREATED

        expected_farm = await farm_repository.get_by_id(UUID(result.json()["id"]))
        farmlands = await farmland_repository.get_all_for_farm(expected_farm.id)

        assert len(farmlands) == 3
        for farmland in farmlands:
            assert farmland.base_game_state is None

    def test_create_farm_returns_404_if_no_map_is_found(self, client, session):
        """
        Test that when creating a farm with a map_id, it returns a
        404 if the map is not found.
        :param client: FastAPI test client
        :param session: the user's session
        """

        payload = {
            "map_id": 1234,
        }

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_404_NOT_FOUND
        assert result.json() == {"detail": "Map not found."}

    def test_create_farm_returns_validation_error(self, client, session):
        """
        Testing creating a farm raises a 422 error if map_id is not provided.
        :param client: FastAPI test client
        :param session: the user's session
        """

        payload = {
            "name": "test-farm",
            "description": "test-description",
        }

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_update_farm(self, client, session, user_id, farm_repository):
        """
        Test updating a value in a farm record
        :param client: FastAPI test client
        :param session: the user's session
        :param user_id: the id of the unit test user
        """

        expected_farm = await farm_repository.create(
            name="Old farm name",
            description="test description",
            map_name="test map",
            owner_id=user_id,
        )

        payload = {"name": "New farm name", "description": "new desc", "difficulty": "hard"}

        result = client.patch(f"{self.url}/{expected_farm.id}", json=payload)
        assert result.status_code == status.HTTP_204_NO_CONTENT

    async def test_delete_farm(self, client, session, user_id, farm_repository):
        """
        Test deleting a farm record
        :param client: FastAPI test client
        :param session: the user's session
        :param user_id: the id of the unit test user
        """

        expected_farm = await farm_repository.create(
            name="test name", description="test description", map_name="test map", owner_id=user_id
        )

        result = client.delete(f"{self.url}/{expected_farm.id}")
        assert result.status_code == status.HTTP_204_NO_CONTENT

    def test_create_farm_returns_503_if_service_unavailable(self, client, session, mocker):
        """
        Test that when the farmhand-data-api is unavailable, it returns a 503.
        :param client: FastAPI test client
        :param session: the user's session
        :param mocker: pytest-mock fixture
        """
        mocker.patch(
            "src.api.routes.farm_routes.FarmService.create_farm",
            side_effect=ServiceUnavailableError,
        )

        payload = {"map_id": 123456}

        result = client.post(self.url, json=payload)
        assert result.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert result.json() == {"detail": "Unable to communicate with farmhand-data-api."}

    def test_get_farm_metrics(self, client, session, farms, base_game_farmlands, active_season):
        """Test a farm's farm-wide metrics against a hand calculation."""
        result = client.get(f"{self.url}/{farms[0].id}/metrics")

        assert result.status_code == status.HTTP_200_OK
        metrics = result.json()

        owned = [farmland for farmland in base_game_farmlands if farmland.owned]
        assert metrics["owned_farmland_count"] == len(owned)
        assert metrics["total_farmland_count"] == len(base_game_farmlands)
        assert metrics["owned_area_ha"] == sum(float(farmland.size_ha) for farmland in owned)
        assert metrics["field_farmland_count"] == sum(
            1 for farmland in base_game_farmlands if farmland.is_field
        )
        assert metrics["active_season_number"] == active_season.number

    async def test_get_farm_metrics_for_a_different_users_farm(
        self, client, session, farm_repository
    ):
        """
        Test that getting metrics for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.get(f"{self.url}/{other_farm.id}/metrics")
        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_get_crop_history(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test a farm's crop history across two seasons: entries are ordered by
        season then farmland number, a fallow farmland season (season 2, farmland 2) is
        included, and an empty farmland season (season 1, farmland 2) is excluded.
        """
        farm_id = farms[0].id

        client.put(
            f"{self.url}/{farm_id}/seasons/{active_season.number}/farmlands/1",
            json={"crop": "WHEAT"},
        )

        create_result = client.post(f"{self.url}/{farm_id}/seasons")
        season_2_number = create_result.json()["number"]
        client.put(
            f"{self.url}/{farm_id}/seasons/{season_2_number}/farmlands/1",
            json={"crop": "BARLEY"},
        )
        client.put(
            f"{self.url}/{farm_id}/seasons/{season_2_number}/farmlands/2",
            json={"fallow": True},
        )

        result = client.get(f"{self.url}/{farm_id}/crop-history")
        assert result.status_code == status.HTTP_200_OK
        body = result.json()

        assert body["seasons"] == [
            {"number": 1, "status": "active"},
            {"number": 2, "status": "planned"},
        ]
        assert body["entries"] == [
            {
                "season_number": 1,
                "farmland_number": 1,
                "farmland_name": None,
                "crop": "WHEAT",
                "fallow": False,
                "area_ha": 15.0,
            },
            {
                "season_number": 2,
                "farmland_number": 1,
                "farmland_name": None,
                "crop": "BARLEY",
                "fallow": False,
                "area_ha": 15.0,
            },
            {
                "season_number": 2,
                "farmland_number": 2,
                "farmland_name": None,
                "crop": None,
                "fallow": True,
                "area_ha": 20.0,
            },
        ]

    def test_get_crop_history_excludes_cover_crops(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that a farmland season's cover crop never appears as a crop history entry,
        only its main crop (if any).
        """
        farm_id = farms[0].id

        client.put(
            f"{self.url}/{farm_id}/seasons/{active_season.number}/farmlands/2",
            json={"cover_crop": "OILSEEDRADISH"},
        )

        result = client.get(f"{self.url}/{farm_id}/crop-history")
        assert result.status_code == status.HTTP_200_OK
        assert result.json()["entries"] == []

    async def test_get_crop_history_uses_the_combined_field_size(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farm_crops,
        farmland_repository,
    ):
        """
        Test that a crop history entry for a combined main farmland's season
        uses the combined field size (15.0ha + 20.0ha = 35.0ha), not just its own.
        """
        farm_id = farms[0].id
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        client.put(
            f"{self.url}/{farm_id}/seasons/{active_season.number}/farmlands/{main.number}",
            json={"crop": "WHEAT"},
        )

        result = client.get(f"{self.url}/{farm_id}/crop-history")

        assert result.status_code == status.HTTP_200_OK
        entries = result.json()["entries"]
        assert len(entries) == 1
        assert entries[0]["farmland_number"] == main.number
        assert entries[0]["area_ha"] == pytest.approx(35.0)

    def test_get_crop_history_for_a_farm_with_no_seasons_returns_empty(
        self, client, session, farms
    ):
        """
        Test that a farm with no seasons returns empty seasons and entries lists.
        """
        result = client.get(f"{self.url}/{farms[0].id}/crop-history")

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == {"seasons": [], "entries": []}

    async def test_get_crop_history_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository
    ):
        """
        Test that getting crop history for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.get(f"{self.url}/{other_farm.id}/crop-history")
        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_get_crop_history_for_a_farm_that_does_not_exist_returns_404(self, client, session):
        """
        Test that requesting crop history for a farm that doesn't exist returns a 404.
        """
        result = client.get(f"{self.url}/f5a22bb2-d768-4cbd-a684-4826670d452f/crop-history")

        assert result.status_code == status.HTTP_404_NOT_FOUND
        assert result.json() == {"detail": "Farm not found."}
