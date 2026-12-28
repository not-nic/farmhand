"""
Unit Tests for the Farmland API Routes.
"""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from httpx2 import Response

from src.api.constants import SeasonStatus
from src.api.core.config import settings
from src.api.core.repositories import (
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.services.farmland_service import FarmlandService
from src.api.services.tasks_service import TaskService
from tests.conftest import UNIT_TESTING_USER


@pytest.mark.usefixtures("client", "session")
class TestFarmlandRoutes:
    @staticmethod
    def farmland_url(farm_id: UUID, number: int | None = None, action: str = "") -> str:
        """
        Build a farmland route URL, optionally for one farmland and one of its actions.
        :param farm_id: (UUID) the farm the farmlands belong to.
        :param number: (int | None) the farmland's number, or None for the list route.
        :param action: (str) an action path such as 'combine' or 'sell'.
        :return: (str) the route URL.
        """
        number_path = f"/{number}" if number is not None else ""
        action_path = f"/{action}" if action else ""
        return f"{settings.API_V1_STR}/farms/{farm_id}/farmlands{number_path}{action_path}"

    def combine(
        self, client: TestClient, farm_id: UUID, main_number: int, numbers: list[int]
    ) -> Response:
        """
        Combine farmlands into a main farmland through the combine route.
        :param client: (TestClient) FastAPI test client.
        :param farm_id: (UUID) the farm the farmlands belong to.
        :param main_number: (int) the main farmland's number.
        :param numbers: (list[int]) the farmland numbers to combine in.
        :return: (Response) the combine route's response.
        """
        return client.post(
            self.farmland_url(farm_id, main_number, "combine"), json={"farmland_numbers": numbers}
        )

    @pytest.fixture
    def farm_repository(self, db):
        """
        Farm Repository Instance fixture.
        :param db: database session fixture.
        :return: farm repository instance.
        """
        return FarmRepository(db)

    @pytest.fixture
    def season_farmland_repository(self, db):
        """
        SeasonFarmland Repository Instance fixture.
        :param db: database session fixture.
        :return: season farmland repository instance.
        """
        return SeasonFarmlandRepository(db)

    @pytest.fixture
    def farmland_repository(self, db):
        """
        Farmland Repository Instance fixture.
        :param db: database session fixture.
        :return: farmland repository instance.
        """
        return FarmlandRepository(db)

    @pytest.fixture
    async def planned_season(self, farm, active_season, db):
        """
        Planned season (number 2) fixture, created with no farmland seasons.
        :param farm: farm fixture.
        :param active_season: active season fixture.
        :param db: database session fixture.
        :return: the planned season.
        """
        return await SeasonRepository(db).create(
            farm_id=farm.id, number=2, status=SeasonStatus.PLANNED
        )

    @pytest.fixture
    async def fourth_farmland(self, farm, base_game_farmlands, farmland_repository):
        """
        An extra owned farmland (number 4, 5ha, no soil data) fixture.
        :param farm: farm fixture.
        :param base_game_farmlands: base game farmlands fixture.
        :param farmland_repository: farmland repository fixture.
        :return: the extra farmland.
        """
        return await farmland_repository.create(
            farm_id=farm.id, number=4, size_ha=Decimal("5.0"), owned=True, soil_types=None
        )

    def test_get_all_farmlands_for_a_base_game_farm(self, client, farm, base_game_farmlands):
        """
        Test that every farmland is returned for a base game farm.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        """
        result = client.get(self.farmland_url(farm.id))

        assert result.status_code == status.HTTP_200_OK
        assert [farmland["number"] for farmland in result.json()["farmlands"]] == [1, 2, 3]

    def test_get_all_farmlands_for_a_precision_farming_farm(
        self, client, farms, precision_farming_farmlands
    ):
        """
        Test that every farmland is returned for a precision farming farm.
        :param client: (TestClient) FastAPI test client.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_farmlands: (list[Farmland]) precision farming farmlands fixture.
        """
        result = client.get(self.farmland_url(farms[1].id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(precision_farming_farmlands)

    @pytest.mark.parametrize(
        "query, expected_numbers",
        [
            ("owned=true", [1, 2]),
            ("owned=false", [3]),
            ("type=meadow", [2]),
            ("type=field", [1, 3]),
        ],
    )
    def test_get_farmlands_filtered(
        self, client, farm, base_game_farmlands, query, expected_numbers
    ):
        """
        Test that the 'owned' and 'type' queries filter farmlands when farmland 2 is a meadow.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param query: (str) the query string to filter by.
        :param expected_numbers: (list[int]) the farmland numbers expected back.
        """
        client.patch(self.farmland_url(farm.id, 2), json={"type": "meadow"})

        result = client.get(f"{self.farmland_url(farm.id)}?{query}")

        assert [farmland["number"] for farmland in result.json()["farmlands"]] == expected_numbers

    def test_get_farmland_by_number(self, client, farm, base_game_farmland):
        """
        Test that a farmland's details are returned when it's fetched by number.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) base game farmland fixture.
        """
        result = client.get(self.farmland_url(farm.id, base_game_farmland.number))

        expected = FarmlandService.get_farmland_details(base_game_farmland)
        assert result.status_code == status.HTTP_200_OK
        assert result.json() == expected.model_dump(mode="json", exclude_none=True)

    def test_get_farmland_returns_soil_zones(self, client, farm, zoned_farmland, soil_zones):
        """
        Test that a farmland's soil zones are returned when it's fetched by number.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param zoned_farmland: (Farmland) a farmland with soil zones.
        :param soil_zones: (dict) the soil zones set on the farmland.
        """
        result = client.get(self.farmland_url(farm.id, zoned_farmland.number))

        assert result.json()["soil_zones"] == soil_zones

    def test_get_farmland_that_does_not_exist(self, client, farm):
        """
        Test that a 404 is returned when the farmland number doesn't exist.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        """
        result = client.get(self.farmland_url(farm.id, 66))

        assert result.status_code == status.HTTP_404_NOT_FOUND
        assert result.json() == {"detail": "Farmland not found."}

    async def test_get_farmland_for_a_different_users_farm(self, client, farm_repository):
        """
        Test that a 403 is returned when the farm belongs to a different user.
        :param client: (TestClient) FastAPI test client.
        :param farm_repository: (FarmRepository) farm repository fixture.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm", description="description", map_name="map", owner_id=uuid4()
        )

        result = client.get(self.farmland_url(other_farm.id, 1))

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    def test_update_farmland_on_base_game_farm(self, client, farm, base_game_farmland):
        """
        Test that a base game farmland's name and work state are updated.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) base game farmland fixture.
        """
        url = self.farmland_url(farm.id, base_game_farmland.number)
        payload = {"name": "Top Fields", "fertilized": "none", "limed": False}

        result = client.patch(url, json=payload)

        assert result.status_code == status.HTTP_204_NO_CONTENT
        farmland = client.get(url).json()
        assert {key: farmland[key] for key in payload} == payload

    @pytest.mark.parametrize("field, value", [("plowed", True), ("weeds", "sprayed")])
    def test_update_farmland_rejects_removed_work_state_fields(
        self, client, farm, base_game_farmland, field, value
    ):
        """
        Test that updating a farmland with a removed work-state field
        (plowed, rolled, mulched, weeds) returns a 422: field work now
        lives in the season's flag chips instead.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) base game farmland fixture.
        :param field: (str) the removed field to send.
        :param value: the value to send for the removed field.
        """
        url = self.farmland_url(farm.id, base_game_farmland.number)

        result = client.patch(url, json={field: value})

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_update_farmland_rejects_unknown_fields(
        self, client, farms, precision_farming_farmland
    ):
        """
        Test that updating a farmland with unknown fields (e.g. the removed
        nitrogen_level/ph_level precision state) returns a 422.
        :param client: (TestClient) FastAPI test client.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_farmland: (Farmland) precision farming farmland fixture.
        """
        url = self.farmland_url(farms[1].id, precision_farming_farmland.number)
        payload = {"nitrogen_level": 123, "ph_level": 9.0}

        result = client.patch(url, json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_patch_type_removes_and_re_adds_farmland_seasons(
        self, client, farm, base_game_farmland, active_season, season_farmland_repository
    ):
        """
        Test that a farmland's unstarted farmland season is removed when it's marked as a meadow, and re-added when it's a field.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) an owned field with a farmland season in the active season.
        :param active_season: (Season) active season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        url = self.farmland_url(farm.id, base_game_farmland.number)

        client.patch(url, json={"type": "meadow"})
        removed = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, base_game_farmland.id
        )
        client.patch(url, json={"type": "field"})
        re_added = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, base_game_farmland.id
        )

        assert removed is None
        assert re_added is not None

    async def test_patch_type_on_a_member_farmland_creates_no_farmland_season(
        self, client, farm, base_game_farmlands, active_season, season_farmland_repository
    ):
        """
        Test that no farmland season is created when a combined field's member is marked as a field.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        main, member, _ = base_game_farmlands
        client.patch(self.farmland_url(farm.id, member.number), json={"type": "meadow"})
        self.combine(client, farm.id, main.number, [member.number])

        client.patch(self.farmland_url(farm.id, member.number), json={"type": "field"})

        farmland_season = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, member.id
        )
        assert farmland_season is None

    async def test_purchase_unowned_farmland(
        self,
        client,
        farm,
        base_game_farmlands,
        active_season,
        planned_season,
        season_farmland_repository,
    ):
        """
        Test that a farmland is owned with farmland seasons in the active and planned seasons when it's purchased.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param planned_season: (Season) planned season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        *_, unowned = base_game_farmlands
        url = self.farmland_url(farm.id, unowned.number)

        result = client.post(f"{url}/purchase")

        assert result.status_code == status.HTTP_204_NO_CONTENT
        assert client.get(url).json()["owned"] is True
        for season in (active_season, planned_season):
            assert await season_farmland_repository.get_by_season_and_farmland(
                season.id, unowned.id
            )

    async def test_purchase_a_marked_farmland_creates_no_farmland_season(
        self, client, farm, base_game_farmlands, active_season, season_farmland_repository
    ):
        """
        Test that no farmland season is created when a farmland marked as a yard is purchased.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        *_, unowned = base_game_farmlands
        url = self.farmland_url(farm.id, unowned.number)
        client.patch(url, json={"type": "yard"})

        client.post(f"{url}/purchase")

        farmland_season = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, unowned.id
        )
        assert farmland_season is None

    async def test_purchase_farmland_does_not_duplicate_an_existing_farmland_season(
        self, client, farm, base_game_farmlands, active_season, season_farmland_repository
    ):
        """
        Test that an existing farmland season is kept when a farmland that already has one is purchased.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        *_, unowned = base_game_farmlands
        existing_farmland_season_id = (
            await season_farmland_repository.create(
                season_id=active_season.id, farmland_id=unowned.id, notes="kept from before"
            )
        ).id

        client.post(self.farmland_url(farm.id, unowned.number, "purchase"))

        farmland_season = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, unowned.id
        )
        assert farmland_season.id == existing_farmland_season_id

    async def test_sell_owned_farmland(
        self,
        client,
        farm,
        base_game_farmland,
        active_season,
        planned_season,
        season_farmland_repository,
    ):
        """
        Test that a sold farmland is unowned, its unstarted farmland season is deleted and its started farmland season is kept.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) an owned field with a farmland season in the active season.
        :param active_season: (Season) active season fixture.
        :param planned_season: (Season) planned season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        url = self.farmland_url(farm.id, base_game_farmland.number)
        await season_farmland_repository.create(
            season_id=planned_season.id, farmland_id=base_game_farmland.id
        )
        active_farmland_season = await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, base_game_farmland.id
        )
        await season_farmland_repository.update(active_farmland_season, notes="Sown already.")

        result = client.post(f"{url}/sell")

        assert result.status_code == status.HTTP_204_NO_CONTENT
        assert client.get(url).json()["owned"] is False
        assert await season_farmland_repository.get_by_season_and_farmland(
            active_season.id, base_game_farmland.id
        )
        assert not await season_farmland_repository.get_by_season_and_farmland(
            planned_season.id, base_game_farmland.id
        )

    @pytest.mark.parametrize(
        "number, action, detail",
        [(1, "purchase", "Farmland 1 is already owned."), (3, "sell", "Farmland 3 is not owned.")],
    )
    def test_purchase_or_sell_returns_409(
        self, client, farm, base_game_farmlands, number, action, detail
    ):
        """
        Test that a 409 is returned when an owned farmland is purchased or an unowned one is sold.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param number: (int) the farmland number to act on.
        :param action: (str) 'purchase' or 'sell'.
        :param detail: (str) the expected error detail.
        """
        result = client.post(self.farmland_url(farm.id, number, action))

        assert result.status_code == status.HTTP_409_CONFLICT
        assert result.json() == {"detail": detail}

    @pytest.mark.parametrize("number", [1, 2], ids=["main", "member"])
    def test_sell_a_combined_farmland_returns_409(self, client, farm, base_game_farmlands, number):
        """
        Test that a 409 is returned when a farmland in a combined field is sold.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param number: (int) the farmland number to sell.
        """
        self.combine(client, farm.id, 1, [2])

        result = client.post(self.farmland_url(farm.id, number, "sell"))

        assert result.status_code == status.HTTP_409_CONFLICT
        assert "Uncombine first" in result.json()["detail"]

    def test_get_farmland_history(
        self, client, farm, base_game_farmland, active_season, farm_crops
    ):
        """
        Test that a farmland's history returns its farmland seasons' crop and cover crop.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmland: (Farmland) base game farmland fixture.
        :param active_season: (Season) active season fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        client.put(
            f"{settings.API_V1_STR}/farms/{farm.id}/seasons/{active_season.number}"
            f"/farmlands/{base_game_farmland.number}",
            json={"crop": "WHEAT", "cover_crop": "OILSEEDRADISH"},
        )

        result = client.get(self.farmland_url(farm.id, base_game_farmland.number, "history"))

        assert result.status_code == status.HTTP_200_OK
        assert [
            (entry["crop"], entry["cover_crop"], entry["fallow"]) for entry in result.json()
        ] == [("WHEAT", "OILSEEDRADISH", False)]

    def test_get_farmland_history_for_a_farmland_with_no_farmland_seasons(
        self, client, farm, base_game_farmlands
    ):
        """
        Test that an empty history is returned when a farmland has no farmland seasons.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        """
        result = client.get(self.farmland_url(farm.id, 3, "history"))

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == []

    async def test_combine_farmlands(
        self,
        client,
        db,
        farm,
        base_game_farmlands,
        active_season,
        planned_season,
        season_farmland_repository,
        general_board,
    ):
        """
        Test that combining links the member, moves its tasks, and deletes its active and planned farmland seasons.
        :param client: (TestClient) FastAPI test client.
        :param db: (Session) database session fixture.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param planned_season: (Season) planned season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        :param general_board: (TaskBoard) general task board fixture.
        """
        main, member, _ = base_game_farmlands
        await season_farmland_repository.create(season_id=planned_season.id, farmland_id=member.id)
        todo_column = next(column for column in general_board.columns if not column.is_done)
        task = await TaskService(db).create_task(
            "Spray the member field",
            farm_id=farm.id,
            board_id=general_board.id,
            column_id=todo_column.id,
            farmland_id=member.id,
        )

        result = self.combine(client, farm.id, main.number, [member.number])

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == [member.number]
        await db.refresh(member)
        await db.refresh(task)
        assert member.combined_into_id == main.id
        assert task.farmland_id == main.id
        for season in (active_season, planned_season):
            assert not await season_farmland_repository.get_by_season_and_farmland(
                season.id, member.id
            )

    async def test_combine_farmlands_keeps_completed_farmland_seasons(
        self, client, farm, base_game_farmlands, season_farmland_repository, db
    ):
        """
        Test that a member's completed-farmland season is kept as history when it's combined.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        :param db: (Session) database session fixture.
        """
        main, member, _ = base_game_farmlands
        completed_season = await SeasonRepository(db).create(
            farm_id=farm.id, number=0, status=SeasonStatus.COMPLETED
        )
        await season_farmland_repository.create(
            season_id=completed_season.id, farmland_id=member.id
        )

        self.combine(client, farm.id, main.number, [member.number])

        assert await season_farmland_repository.get_by_season_and_farmland(
            completed_season.id, member.id
        )

    def test_combine_farmlands_adds_to_an_existing_group(
        self, client, farm, base_game_farmlands, fourth_farmland
    ):
        """
        Test that farmlands are added to an existing group when duplicates are listed.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param fourth_farmland: (Farmland) an extra owned farmland, number 4.
        """
        self.combine(client, farm.id, 1, [2])

        result = self.combine(client, farm.id, 1, [4, 4])

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == [2, 4]

    @pytest.mark.parametrize(
        "already_combined, main_number, numbers",
        [
            (False, 3, [1]),
            (True, 2, [1]),
            (False, 1, [3]),
            (True, 4, [2]),
            (True, 4, [1]),
            (False, 1, [1]),
        ],
        ids=[
            "unowned main",
            "main is a member",
            "unowned listed",
            "listed is a member",
            "listed has members",
            "main lists itself",
        ],
    )
    def test_combine_farmlands_returns_409(
        self, client, farm, fourth_farmland, already_combined, main_number, numbers
    ):
        """
        Test that a 409 is returned when the combination is invalid.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param fourth_farmland: (Farmland) an extra owned farmland, number 4.
        :param already_combined: (bool) whether farmland 2 is combined into 1 first.
        :param main_number: (int) the main farmland's number.
        :param numbers: (list[int]) the farmland numbers to combine in.
        """
        if already_combined:
            self.combine(client, farm.id, 1, [2])

        result = self.combine(client, farm.id, main_number, numbers)

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_an_unknown_number_returns_404(
        self, client, farm, base_game_farmlands
    ):
        """
        Test that a 404 is returned when a listed farmland number doesn't exist.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        """
        result = self.combine(client, farm.id, 1, [9999])

        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_uncombine_a_member_creates_fresh_farmland_seasons(
        self,
        client,
        farm,
        base_game_farmlands,
        active_season,
        planned_season,
        season_farmland_repository,
    ):
        """
        Test that a released member gets farmland seasons in the active and planned seasons.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param active_season: (Season) active season fixture.
        :param planned_season: (Season) planned season fixture.
        :param season_farmland_repository: (SeasonFarmlandRepository) season farmland repository.
        """
        main, member, _ = base_game_farmlands
        self.combine(client, farm.id, main.number, [member.number])

        result = client.post(
            self.farmland_url(farm.id, main.number, "uncombine"),
            json={"farmland_numbers": [member.number]},
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == []
        for season in (active_season, planned_season):
            assert await season_farmland_repository.get_by_season_and_farmland(season.id, member.id)

    def test_uncombine_with_no_body_splits_the_whole_group(
        self, client, farm, base_game_farmlands, fourth_farmland
    ):
        """
        Test that every member is released when no farmland numbers are given.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param fourth_farmland: (Farmland) an extra owned farmland, number 4.
        """
        self.combine(client, farm.id, 1, [2, 4])

        result = client.post(self.farmland_url(farm.id, 1, "uncombine"))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == []

    @pytest.mark.parametrize(
        "already_combined, body",
        [(False, None), (True, {"farmland_numbers": [3]})],
        ids=["no members", "not a member"],
    )
    def test_uncombine_returns_409(self, client, farm, base_game_farmlands, already_combined, body):
        """
        Test that a 409 is returned when there's nothing to uncombine.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmlands 1 and 2 owned, 3 unowned.
        :param already_combined: (bool) whether farmland 2 is combined into 1 first.
        :param body: (dict | None) the uncombine request body.
        """
        if already_combined:
            self.combine(client, farm.id, 1, [2])

        result = client.post(self.farmland_url(farm.id, 1, "uncombine"), json=body)

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_get_farmland_response_includes_combined_field_details(
        self, client, farm, base_game_farmlands
    ):
        """
        Test that the main and member responses describe the combined field.
        :param client: (TestClient) FastAPI test client.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmland 1 is 15ha, 2 is 20ha, 3 is unowned.
        """
        self.combine(client, farm.id, 1, [2])

        main = client.get(self.farmland_url(farm.id, 1)).json()
        member = client.get(self.farmland_url(farm.id, 2)).json()
        unowned = client.get(self.farmland_url(farm.id, 3)).json()

        assert main["member_numbers"] == [2]
        assert main["size_ha"] == pytest.approx(15.0)
        assert main["field_size_ha"] == pytest.approx(35.0)
        assert main["field_outline"]
        assert "combined_into_number" not in main
        assert member["combined_into_number"] == 1
        assert member["field_size_ha"] == pytest.approx(20.0)
        assert "field_outline" not in unowned

    async def test_field_soil_types_are_weighted_by_area(
        self, farm, base_game_farmlands, fourth_farmland, farmland_repository
    ):
        """
        Test that a combined field's size and soil split are weighted by area, ignoring farmlands without soil data.
        :param farm: (Farm) base game farm fixture.
        :param base_game_farmlands: (list[Farmland]) farmland 1 is 15ha loam, 2 is 20ha sandy loam.
        :param fourth_farmland: (Farmland) an extra 5ha farmland with no soil data.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        """
        main, member, _ = base_game_farmlands
        await farmland_repository.update(member, combined_into_id=main.id)
        await farmland_repository.update(fourth_farmland, combined_into_id=main.id)

        await farmland_repository.refresh(main, ["members"])
        main = await farmland_repository.get_farmland_by_number(main.number, farm.id)

        assert main.field_size_ha == pytest.approx(40.0)
        assert main.field_soil_types == pytest.approx(
            {"loam": 100 * 15 / 35, "sandy_loam": 100 * 20 / 35}
        )

    async def test_field_soil_zones_merge_members_per_soil_type(
        self, farm, zoned_farmland, soil_zones, base_game_farmlands, farmland_repository
    ):
        """
        Test that a combined field's soil zones concatenate its members' polygons per soil type.
        :param farm: (Farm) base game farm fixture.
        :param zoned_farmland: (Farmland) farmland 1, with a loam polygon.
        :param soil_zones: (dict) the loam polygon on farmland 1.
        :param base_game_farmlands: (list[Farmland]) farmland 2 is the member.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        """
        member = base_game_farmlands[1]
        member_polygon = [[10, 10], [20, 10], [20, 20]]
        await farmland_repository.update(
            member,
            combined_into_id=zoned_farmland.id,
            soil_zones={"loam": [member_polygon], "silty_clay": [member_polygon]},
        )

        await farmland_repository.refresh(zoned_farmland, ["members"])
        main = await farmland_repository.get_farmland_by_number(zoned_farmland.number, farm.id)

        assert main.field_soil_zones == {
            "loam": [*soil_zones["loam"], member_polygon],
            "silty_clay": [member_polygon],
        }

    async def test_field_soil_types_is_none_when_group_has_no_soil_data(
        self, farm, farmland_repository
    ):
        """
        Test that a combined field's soil split is None when none of its farmlands have soil data.
        :param farm: (Farm) base game farm fixture.
        :param farmland_repository: (FarmlandRepository) farmland repository fixture.
        """
        main = await farmland_repository.create(
            farm_id=farm.id, number=101, size_ha=Decimal("10.0"), owned=True, soil_types=None
        )
        member = await farmland_repository.create(
            farm_id=farm.id, number=102, size_ha=Decimal("5.0"), owned=True, soil_types=None
        )
        await farmland_repository.update(member, combined_into_id=main.id)

        main = await farmland_repository.get_farmland_by_number(main.number, farm.id)

        assert main.field_soil_types is None
