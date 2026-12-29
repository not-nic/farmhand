"""
Unit Tests for the Season API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import FarmlandType, SeasonStatus
from src.api.core.config import settings
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.services.planning import EstimateService
from tests.conftest import UNIT_TESTING_USER


@pytest.mark.usefixtures("client", "session")
class TestSeasonRoutes:
    @staticmethod
    def season_url(farm_id: UUID, number: int | None = None, suffix: str = "") -> str:
        """season url util method"""
        number_path = f"/{number}" if number is not None else ""
        return f"{settings.API_V1_STR}/farms/{farm_id}/seasons{number_path}{suffix}"

    @pytest.fixture
    def farm_repository(self, db):
        """Farm Repository Instance fixture."""
        return FarmRepository(db)

    @pytest.fixture
    def season_repository(self, db):
        """Season Repository Instance fixture."""
        return SeasonRepository(db)

    @pytest.fixture
    def season_farmland_repository(self, db):
        """SeasonFarmland Repository Instance fixture."""
        return SeasonFarmlandRepository(db)

    @pytest.fixture
    def farmland_repository(self, db):
        """Farmland Repository Instance fixture."""
        return FarmlandRepository(db)

    def test_get_seasons_for_a_farm(self, client, session, farms, active_season):
        """
        Test that a farm's seasons can be retrieved, ordered by number.
        :param active_season: active season fixture.
        """
        result = client.get(self.season_url(farm_id=farms[0].id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 1
        assert result.json()["seasons"][0]["number"] == 1
        assert result.json()["seasons"][0]["status"] == "active"

    async def test_get_seasons_for_a_different_users_farm(self, client, session, farm_repository):
        """
        Test that getting seasons for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.get(self.season_url(farm_id=other_farm.id))

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    async def test_create_planned_season(
        self, client, session, farms, active_season, base_game_farmlands, season_farmland_repository
    ):
        """
        Test that creating the planned season creates farmland seasons for every currently
        owned farmland (numbers 1 and 2), but not the unowned one (number 3).
        """
        result = client.post(self.season_url(farm_id=farms[0].id))

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["number"] == 2
        assert result.json()["status"] == "planned"

        planned_season_id = UUID(result.json()["id"])
        farmland_seasons = await season_farmland_repository.get_all_for_season(planned_season_id)
        owned_numbers = {farmland.number for farmland in base_game_farmlands if farmland.owned}

        assert {
            farmland_season.farmland.number for farmland_season in farmland_seasons
        } == owned_numbers

    def test_create_planned_season_when_one_already_exists_returns_409(
        self, client, session, farms, active_season
    ):
        """
        Test that creating a second planned season returns a 409 conflict.
        """
        first_result = client.post(self.season_url(farm_id=farms[0].id))
        assert first_result.status_code == status.HTTP_201_CREATED

        second_result = client.post(self.season_url(farm_id=farms[0].id))
        assert second_result.status_code == status.HTTP_409_CONFLICT

    def test_get_season_board(self, client, session, farms, active_season, farmland_seasons):
        """
        Test that a season's board returns every farmland season, with the farmland's
        details, crop and flags.
        """
        result = client.get(self.season_url(farm_id=farms[0].id, number=active_season.number))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["number"] == 1
        assert len(result.json()["farmlands"]) == len(farmland_seasons)

        farmland_season_json = next(
            farmland_season
            for farmland_season in result.json()["farmlands"]
            if farmland_season["farmland_number"] == 1
        )
        assert farmland_season_json["crop"] is None
        assert farmland_season_json["fallow"] is False

    def test_get_season_that_does_not_exist_returns_404(self, client, session, farms):
        """
        Test that requesting a season number that doesn't exist returns a 404.
        """
        result = client.get(self.season_url(farm_id=farms[0].id, number=99))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_start_season(
        self, client, session, farms, active_season, base_game_farmlands, season_repository
    ):
        """
        Test starting a planned season completes the current active season and
        activates the new one, creating farmland seasons for owned farmlands.
        """
        create_result = client.post(self.season_url(farm_id=farms[0].id))
        planned_number = create_result.json()["number"]

        start_result = client.post(
            self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start")
        )
        assert start_result.status_code == status.HTTP_204_NO_CONTENT

        await season_repository.refresh(active_season)
        completed_season = await season_repository.get_by_number(farms[0].id, active_season.number)
        new_active_season = await season_repository.get_by_number(farms[0].id, planned_number)

        assert completed_season.status == SeasonStatus.COMPLETED
        assert completed_season.completed_at is not None
        assert new_active_season.status == SeasonStatus.ACTIVE
        assert new_active_season.started_at is not None

    @pytest.mark.parametrize(
        "start_body, expected_status",
        [
            (None, "growing"),
            ({"harvest_remaining": False}, "growing"),
            ({"harvest_remaining": True}, "harvested"),
        ],
    )
    def test_start_season_marks_unfinished_farmland_seasons_harvested_only_when_asked(
        self, client, session, farms, active_season, farm_crops, start_body, expected_status
    ):
        """
        Test that starting a season harvests the outgoing season's growing farmland seasons only with harvest_remaining.
        """
        farm_url = self.season_url(farm_id=farms[0].id, number=active_season.number)
        client.put(f"{farm_url}/farmlands/1", json={"crop": "WHEAT"})
        planned_number = client.post(self.season_url(farm_id=farms[0].id)).json()["number"]

        start_result = client.post(
            self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start"),
            json=start_body,
        )
        farmland_season = client.get(f"{farm_url}/farmlands/1")

        assert start_result.status_code == status.HTTP_204_NO_CONTENT
        assert farmland_season.json()["crop_status"] == expected_status

    def test_start_season_leaves_fallow_farmland_seasons_unharvested_with_harvest_remaining(
        self, client, session, farms, active_season
    ):
        """
        Test that harvest_remaining doesn't mark a fallow farmland season as harvested.
        """
        farm_url = self.season_url(farm_id=farms[0].id, number=active_season.number)
        client.put(f"{farm_url}/farmlands/1", json={"fallow": True})
        planned_number = client.post(self.season_url(farm_id=farms[0].id)).json()["number"]

        client.post(
            self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start"),
            json={"harvest_remaining": True},
        )

        assert client.get(f"{farm_url}/farmlands/1").json()["harvested_at"] is None

    def test_start_season_that_is_not_planned_returns_409(
        self, client, session, farms, active_season
    ):
        """
        Test that starting a season that isn't 'planned' returns a 409 conflict.
        """
        result = client.post(
            self.season_url(farm_id=farms[0].id, number=active_season.number, suffix="/start")
        )
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_get_season_farmland(self, client, session, farms, active_season, farmland_seasons):
        """
        Test that a single farmland season can be retrieved by its farmland number.
        """
        farmland_season = farmland_seasons[0]

        result = client.get(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}"
            f"/farmlands/{farmland_season.farmland.number}"
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["farmland_number"] == farmland_season.farmland.number
        assert result.json()["crop"] is None

    def test_get_season_farmland_that_does_not_exist_returns_404(
        self, client, session, farms, active_season
    ):
        """
        Test that getting a farmland season for an unowned farmland (with no farmland season) returns a 404.
        """
        result = client.get(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/3"
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_update_season_farmland_sets_crop_and_notes(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test updating a farmland season's crop, cover crop and notes. 'cover_crop' is a
        reference to one of the farm's cover crops (Oilseed Radish).
        """
        payload = {
            "crop": "WHEAT",
            "cover_crop": "OILSEEDRADISH",
            "notes": "Looking good.",
        }

        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json=payload,
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["crop"] == "WHEAT"
        assert result.json()["cover_crop"] == "OILSEEDRADISH"
        assert result.json()["notes"] == "Looking good."

    def test_update_season_farmland_clears_crop_when_null(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that explicitly setting 'crop' to null clears the farmland season's crop.
        """
        url = f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1"

        set_result = client.put(url, json={"crop": "WHEAT"})
        assert set_result.json()["crop"] == "WHEAT"

        clear_result = client.put(url, json={"crop": None})
        assert clear_result.status_code == status.HTTP_200_OK
        assert clear_result.json()["crop"] is None

    def test_update_season_farmland_clears_cover_crop_when_null(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that explicitly setting 'cover_crop' to null clears the farmland season's cover crop.
        """
        url = f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1"

        set_result = client.put(url, json={"cover_crop": "OILSEEDRADISH"})
        assert set_result.json()["cover_crop"] == "OILSEEDRADISH"

        clear_result = client.put(url, json={"cover_crop": None})
        assert clear_result.status_code == status.HTTP_200_OK
        assert clear_result.json()["cover_crop"] is None

    def test_update_season_farmland_swaps_fallow_and_crop(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that a farmland season's crop and fallow replace each other when either is set,
        and that changing the crop resets 'crop_status' back to 'growing'.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) unit test user session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        url = f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1"
        client.put(url, json={"crop": "WHEAT"})
        client.put(url, json={"crop_status": "harvested"})

        fallow = client.put(url, json={"fallow": True}).json()
        planted = client.put(url, json={"crop": "BARLEY"}).json()

        assert (fallow["crop"], fallow["fallow"]) == (None, True)
        assert (fallow["crop_status"], fallow["harvested_at"]) == ("growing", None)
        assert (planted["crop"], planted["fallow"]) == ("BARLEY", False)
        assert (planted["crop_status"], planted["harvested_at"]) == ("growing", None)

    def test_update_season_farmland_clearing_the_crop_ends_fallow(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that setting a fallow farmland season's crop to none takes it out of
        fallow, leaving it with no crop.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) unit test user session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        url = f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1"
        client.put(url, json={"fallow": True})

        cleared = client.put(url, json={"crop": None}).json()

        assert (cleared["crop"], cleared["fallow"]) == (None, False)

    def test_update_season_farmland_with_fallow_and_crop_returns_422(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that a 422 is returned when one update sets both 'fallow' and a
        crop, or an unknown 'crop_status'.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) unit test user session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"fallow": True, "crop": "WHEAT"},
        )

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        status_result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"crop_status": "rotten"},
        )
        assert status_result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_update_season_farmland_with_unknown_crop_returns_404(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that an unknown crop type returns a 404.
        """
        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"crop": "Not A Real Crop"},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_update_season_farmland_for_a_farmland_that_does_not_exist_returns_404(
        self, client, session, farms, active_season
    ):
        """
        Test that updating a farmland season for a farmland number that doesn't exist at
        all on the farm returns a 404.
        """
        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/99",
            json={"notes": "Nope."},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_update_season_farmland_creates_farmland_season_if_missing(
        self, client, session, farms, active_season, base_game_farmlands, farmland_repository
    ):
        """
        Test that updating a farmland season for an owned farmland without an existing farmland season
        creates it.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)
        await farmland_repository.update(unowned, owned=True)

        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}"
            f"/farmlands/{unowned.number}",
            json={"notes": "New notes."},
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["farmland_number"] == unowned.number
        assert result.json()["notes"] == "New notes."

    def test_update_season_farmland_for_unowned_farmland_returns_409(
        self, client, session, farms, active_season, base_game_farmlands
    ):
        """
        Test that updating a farmland season for a farmland that isn't owned returns a 409.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}"
            f"/farmlands/{unowned.number}",
            json={"notes": "Shouldn't work."},
        )
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_update_season_farmland_sets_and_clears_harvested_at(
        self, client, session, farms, active_season
    ):
        """
        Test that 'harvested_at' can be set and cleared directly, and is
        stamped when 'crop_status' moves to harvested and cleared when it
        moves back.
        """
        url = f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1"

        harvested_result = client.put(url, json={"harvested_at": "2026-08-01T12:00:00"})
        assert harvested_result.json()["harvested_at"] is not None

        unharvested_result = client.put(url, json={"harvested_at": None})
        assert unharvested_result.json()["harvested_at"] is None

        ready_result = client.put(url, json={"crop_status": "ready"})
        assert ready_result.json()["crop_status"] == "ready"
        assert ready_result.json()["harvested_at"] is None

        harvested_result = client.put(url, json={"crop_status": "harvested"})
        assert harvested_result.json()["crop_status"] == "harvested"
        assert harvested_result.json()["harvested_at"] is not None

        growing_result = client.put(url, json={"crop_status": "growing"})
        assert growing_result.json()["crop_status"] == "growing"
        assert growing_result.json()["harvested_at"] is None

    def test_update_season_farmland_on_completed_season_returns_409(
        self, client, session, farms, active_season, season_repository
    ):
        """
        Test that editing a farmland season on a completed season returns a 409 conflict.
        """
        create_result = client.post(self.season_url(farm_id=farms[0].id))
        planned_number = create_result.json()["number"]
        client.post(self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start"))

        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"notes": "Too late."},
        )
        assert result.status_code == status.HTTP_409_CONFLICT

    async def test_get_season_metrics(self, client, session, farms, active_season, farm_crops, db):
        """
        Test a season's metrics against a hand calculation: farmland 1 (15.0ha)
        is planted with wheat, farmland 2 (20.0ha) is fallow.
        """
        client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"crop": "WHEAT"},
        )
        client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/2",
            json={"fallow": True},
        )

        result = client.get(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/metrics"
        )
        assert result.status_code == status.HTTP_200_OK
        metrics = result.json()

        assert metrics["total_area_ha"] == 35.0
        assert metrics["farmed_area_ha"] == 15.0
        assert metrics["crop_split"] == [
            {
                "crop": None,
                "fallow": True,
                "area_ha": 20.0,
                "percent": pytest.approx(20 / 35 * 100),
            },
            {
                "crop": "WHEAT",
                "fallow": False,
                "area_ha": 15.0,
                "percent": pytest.approx(15 / 35 * 100),
            },
        ]

        farmland_repository = FarmlandRepository(db)
        crop_repository = CropRepository(db)
        estimate_service = EstimateService.from_db(db)

        farmland = await farmland_repository.get_farmland_by_number(1, farms[0].id)
        await farmland_repository.refresh(farmland, ["seasons"])
        crop = await crop_repository.get_by_fruit_type(farms[0].id, "WHEAT")
        expected_estimates = estimate_service.build_estimates(
            farmland, crop, farmland.active_season
        )

        assert metrics["estimates"]["potential_yield"] == (
            expected_estimates.estimated_yield.potential_yield
        )
        assert metrics["estimates"]["seed_usage"] == (
            expected_estimates.estimated_seed_usage.seed_usage
        )
        assert metrics["estimates"]["fertilizer_costs"] == (
            expected_estimates.estimated_fertilizer_usage.fertilizer_costs
        )
        assert metrics["estimates"]["harvest_income"] == (
            expected_estimates.estimated_harvest_income
        )

    def test_season_metrics_crop_split_excludes_cover_crops(
        self, client, session, farms, active_season, farm_crops
    ):
        """
        Test that a farmland season's cover crop never appears in the crop split, only its main crop.
        """
        client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/farmlands/1",
            json={"crop": "WHEAT", "cover_crop": "OILSEEDRADISH"},
        )

        result = client.get(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/metrics"
        )

        assert result.status_code == status.HTTP_200_OK
        crops_in_split = {entry["crop"] for entry in result.json()["crop_split"]}
        assert crops_in_split == {"WHEAT"}

    async def test_update_season_farmland_for_a_member_farmland_returns_409(
        self, client, session, farms, active_season, base_game_farmlands, farmland_repository
    ):
        """
        Test that updating a farmland season for a farmland that's a member of a
        combined field returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        result = client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}"
            f"/farmlands/{member.number}",
            json={"notes": "Shouldn't work."},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    async def test_create_planned_season_skips_member_farmlands(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farmland_repository,
        season_farmland_repository,
    ):
        """
        Test that creating the planned season doesn't create a farmland season for a
        farmland that's a member of a combined field, only for its main farmland.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        result = client.post(self.season_url(farm_id=farms[0].id))
        assert result.status_code == status.HTTP_201_CREATED

        planned_season_id = UUID(result.json()["id"])
        farmland_seasons = await season_farmland_repository.get_all_for_season(planned_season_id)

        assert {farmland_season.farmland.number for farmland_season in farmland_seasons} == {
            main.number
        }

    async def test_start_season_skips_member_farmlands(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farmland_repository,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test that starting a season doesn't create a farmland season for a farmland
        that's a member of a combined field, only for its main farmland.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        create_result = client.post(self.season_url(farm_id=farms[0].id))
        planned_number = create_result.json()["number"]
        planned_season = await season_repository.get_by_number(farms[0].id, planned_number)

        # the member's farmland season was never created for the planned season either, so
        # delete the active season's farmland season to simulate a fresh combined group.
        active_farmland_season = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, member.id
        )
        if active_farmland_season is not None:
            await season_farmland_repository.delete(active_farmland_season)

        start_result = client.post(
            self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start")
        )
        assert start_result.status_code == status.HTTP_204_NO_CONTENT

        farmland_seasons = await season_farmland_repository.get_all_for_season(planned_season.id)
        assert {farmland_season.farmland.number for farmland_season in farmland_seasons} == {
            main.number
        }

    async def test_create_planned_season_skips_marked_land(
        self, client, session, farms, active_season, base_game_farmlands, farmland_repository
    ):
        """
        Test that creating the planned season doesn't create a farmland season for a farmland marked as something other than a field.
        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        """
        await farmland_repository.update(base_game_farmlands[1], type=FarmlandType.MEADOW)

        result = client.post(self.season_url(farm_id=farms[0].id))
        board = client.get(self.season_url(farm_id=farms[0].id, number=result.json()["number"]))
        farmland_numbers = {
            farmland_season["farmland_number"] for farmland_season in board.json()["farmlands"]
        }

        assert base_game_farmlands[1].number not in farmland_numbers

    async def test_start_season_skips_marked_land(
        self, client, session, farms, active_season, base_game_farmlands, farmland_repository
    ):
        """
        Test that starting a season doesn't create a farmland season for a farmland marked as something other than a field.
        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        """
        await farmland_repository.update(base_game_farmlands[1], type=FarmlandType.MEADOW)

        create_result = client.post(self.season_url(farm_id=farms[0].id))
        planned_number = create_result.json()["number"]

        client.post(self.season_url(farm_id=farms[0].id, number=planned_number, suffix="/start"))

        board = client.get(self.season_url(farm_id=farms[0].id, number=planned_number))
        farmland_numbers = {
            farmland_season["farmland_number"] for farmland_season in board.json()["farmlands"]
        }

        assert base_game_farmlands[1].number not in farmland_numbers

    @pytest.mark.parametrize(
        "path, key",
        [
            ("seasons/1/plan", "rows"),
            ("seasons/1/metrics", "crop_split"),
            ("crop-history", "entries"),
        ],
    )
    async def test_meadow_crop_is_left_out_of_the_plan_and_dashboard(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farmland_repository,
        farm_crops,
        path,
        key,
    ):
        """
        Test that the season plan, metrics and crop history are empty when every farmland is a meadow with a crop.
        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture, number 1.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        :param farm_crops: (list[Crop]) the farm's crops fixture.
        :param path: (str) the farm endpoint to check.
        :param key: (str) the response's list that should be empty.
        """
        for farmland in base_game_farmlands[:2]:
            await farmland_repository.update(farmland, type=FarmlandType.MEADOW)
            result = client.put(
                f"{self.season_url(farms[0].id, active_season.number)}/farmlands/{farmland.number}",
                json={"crop": "WHEAT"},
            )
            assert result.json()["crop"] == "WHEAT"

        result = client.get(f"{settings.API_V1_STR}/farms/{farms[0].id}/{path}")

        assert result.json()[key] == []

    async def test_season_metrics_use_the_combined_field_size(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that a season's metrics use the combined field size: combining
        farmland 2 (20.0ha) into farmland 1 (15.0ha) and assigning a crop to
        farmland 1's farmland season means the farmed/total area is 35.0ha.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)

        client.post(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/farmlands/{main.number}/combine",
            json={"farmland_numbers": [member.number]},
        )
        client.put(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}"
            f"/farmlands/{main.number}",
            json={"crop": "WHEAT"},
        )

        result = client.get(
            f"{self.season_url(farm_id=farms[0].id, number=active_season.number)}/metrics"
        )

        assert result.status_code == status.HTTP_200_OK
        metrics = result.json()
        assert metrics["total_area_ha"] == pytest.approx(35.0)
        assert metrics["farmed_area_ha"] == pytest.approx(35.0)
        assert metrics["crop_split"] == [
            {"crop": "WHEAT", "fallow": False, "area_ha": pytest.approx(35.0), "percent": 100.0}
        ]
