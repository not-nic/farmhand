"""
Unit Tests for the Farmland API Routes.
"""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import SeasonStatus
from src.api.core.repositories import (
    FarmlandRepository,
    FarmRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
    TaskRepository,
)
from src.api.services.farmland_service import FarmlandService
from src.api.services.tasks_service import TaskService
from src.config import settings
from tests.conftest import UNIT_TESTING_USER


@pytest.mark.usefixtures("client", "session")
class TestFarmlandRoutes:
    @staticmethod
    def farmland_url(farm_id: UUID, number: int | None = None):
        number_path = f"/{number}" if number is not None else ""
        return f"{settings.API_V1_STR}/farms/{farm_id}/farmlands{number_path}"

    @pytest.fixture
    def farm_repository(self, db):
        """
        Farm Repository Instance fixture.
        :param db: database session fixture.
        :return: farm repository instance.
        """
        return FarmRepository(db)

    @pytest.fixture
    def season_repository(self, db):
        """
        Season Repository Instance fixture.
        :param db: database session fixture.
        :return: season repository instance.
        """
        return SeasonRepository(db)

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
    def task_repository(self, db):
        """
        Task Repository Instance fixture.
        :param db: database session fixture.
        :return: task repository instance.
        """
        return TaskRepository(db)

    def test_get_all_farmlands_for_a_base_game_farm(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that all farmlands for a base game farm can be retrieved and returned in
        the correct format.
        :param client: FastAPI test client
        :param session: Current user session
        :param farms: fixture to create farms on test run
        :param base_game_farmlands: fixture of base game farmlands
        """
        result = client.get(self.farmland_url(farm_id=farms[0].id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(base_game_farmlands)

        expected_numbers = {farmland.number for farmland in base_game_farmlands}
        actual_numbers = {farmland["number"] for farmland in result.json()["farmlands"]}
        assert actual_numbers == expected_numbers

    def test_get_all_farmlands_for_a_precision_farming_farm(
        self, client, session, farms, precision_farming_farmlands
    ):
        """
        Test that all farmlands for a precision farming farm can be retrieved and
        returned in the correct format.
        :param client: FastAPI test client
        :param session: Current user session
        :param farms: fixture to create farms on test run
        :param precision_farming_farmlands: fixture of precision farming farmlands
        """
        result = client.get(self.farmland_url(farm_id=farms[1].id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(precision_farming_farmlands)

    def test_get_farmlands_filtered_by_owned(self, client, session, farms, base_game_farmlands):
        """
        Test that the 'owned' query filters farmlands correctly.
        :param base_game_farmlands: fixture of base game farmlands, one of which (number 3) is unowned.
        """
        result = client.get(f"{self.farmland_url(farm_id=farms[0].id)}?owned=true")

        assert result.status_code == status.HTTP_200_OK
        assert all(farmland["owned"] for farmland in result.json()["farmlands"])
        assert result.json()["count"] == 2

        result = client.get(f"{self.farmland_url(farm_id=farms[0].id)}?owned=false")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 1
        assert result.json()["farmlands"][0]["number"] == 3

    def test_get_farmlands_filtered_by_farmable(self, client, session, farms, base_game_farmlands):
        """
        Test that the 'farmable' query filters farmlands correctly.
        :param base_game_farmlands: fixture of base game farmlands, one of which (number 2) isn't farmable.
        """
        result = client.get(f"{self.farmland_url(farm_id=farms[0].id)}?farmable=false")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 1
        assert result.json()["farmlands"][0]["number"] == 2

        result = client.get(f"{self.farmland_url(farm_id=farms[0].id)}?farmable=true")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 2

    def test_get_farmland_by_number(self, db, client, session, farms, base_game_farmland):
        """
        Test that a single farmland can be retrieved from the get endpoint.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        :param base_game_farmland: base game farmland fixture
        """
        expected_farm = farms[0]

        result = client.get(
            self.farmland_url(farm_id=expected_farm.id, number=base_game_farmland.number)
        )

        expected_farmland = FarmlandService.get_farmland_details(base_game_farmland)

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == expected_farmland.model_dump(mode="json", exclude_none=True)

    def test_get_farmland_that_does_not_exist(self, client, session, farms):
        """
        Test that a 404 error is returned when a farmland number does not exist.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        """
        result = client.get(self.farmland_url(farm_id=farms[0].id, number=66))

        assert result.status_code == status.HTTP_404_NOT_FOUND
        assert result.json() == {"detail": "Farmland not found."}

    def test_get_farmland_for_a_different_users_farm(self, client, session, farm_repository):
        """
        Test that accessing farmlands on a farm owned by a different user returns
        a 403 forbidden error, since CurrentFarm rejects the request before the
        farmland is even looked up.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm_repository: farm repository fixture.
        """
        other_farm = farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.get(self.farmland_url(farm_id=other_farm.id, number=1))

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    def test_update_farmland_on_base_game_farm(self, client, session, farms, base_game_farmland):
        """
        Test updating a base game farmland's name and work state.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        :param base_game_farmland: the base game farmland fixture
        """
        payload = {
            "name": "Top Fields",
            "plowed": False,
            "rolled": False,
            "mulched": False,
            "weeds": "sprayed",
            "fertilized": "none",
            "limed": False,
        }

        result = client.patch(
            self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number),
            json=payload,
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(
            self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)
        )
        assert get_result.json()["name"] == "Top Fields"
        assert get_result.json()["fertilized"] == "none"
        assert get_result.json()["limed"] is False

    def test_update_farmland_on_precision_farm(
        self, client, session, farms, precision_farming_farmland
    ):
        """
        Test updating a precision farming farmland's work state.
        :param client: FastAPI test client
        :param session: the user's session
        :param farms: create farms fixture
        :param precision_farming_farmland: the precision farming farmland fixture
        """
        payload = {
            "weeds": "sprayed",
            "nitrogen_level": 123,
            "ph_level": 9.0,
        }

        result = client.patch(
            self.farmland_url(farm_id=farms[1].id, number=precision_farming_farmland.number),
            json=payload,
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(
            self.farmland_url(farm_id=farms[1].id, number=precision_farming_farmland.number)
        )
        assert get_result.json()["nitrogen_level"] == 123
        assert get_result.json()["ph_level"] == 9.0

    def test_purchase_unowned_farmland(self, client, session, farms, base_game_farmlands):
        """
        Test purchasing an unowned farmland marks it as owned.
        :param base_game_farmlands: fixture of base game farmlands, one of which (number 3) is unowned.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/purchase"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.farmland_url(farm_id=farms[0].id, number=unowned.number))
        assert get_result.json()["owned"] is True

    def test_purchase_already_owned_farmland_returns_409(
        self, client, session, farms, base_game_farmland
    ):
        """
        Test that purchasing an already owned farmland returns a 409 conflict.
        :param base_game_farmland: owned base game farmland fixture.
        """
        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)}/purchase"
        )
        assert result.status_code == status.HTTP_409_CONFLICT
        assert result.json() == {
            "detail": f"Farmland {base_game_farmland.number} is already owned."
        }

    def test_sell_owned_farmland(self, client, session, farms, base_game_farmland):
        """
        Test selling an owned farmland marks it as unowned.
        :param base_game_farmland: owned base game farmland fixture.
        """
        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)}/sell"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(
            self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)
        )
        assert get_result.json()["owned"] is False

    def test_sell_unowned_farmland_returns_409(self, client, session, farms, base_game_farmlands):
        """
        Test that selling an unowned farmland returns a 409 conflict.
        :param base_game_farmlands: fixture of base game farmlands, one of which (number 3) is unowned.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/sell"
        )
        assert result.status_code == status.HTTP_409_CONFLICT
        assert result.json() == {"detail": f"Farmland {unowned.number} is not owned."}

    def test_purchase_farmland_creates_cards_in_active_and_planned_seasons(
        self,
        client,
        session,
        farms,
        base_game_farmlands,
        active_season,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test that purchasing a farmland creates a card for it in the active
        season, and in the planned season if one exists.
        """
        planned_season = season_repository.create(
            farm_id=farms[0].id, number=2, status=SeasonStatus.PLANNED
        )
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/purchase"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        active_card = season_farmland_repository.get_by_season_and_farmland(
            active_season.id, unowned.id
        )
        planned_card = season_farmland_repository.get_by_season_and_farmland(
            planned_season.id, unowned.id
        )
        assert active_card is not None
        assert planned_card is not None

    def test_purchase_farmland_sets_needs_plowing_for_a_prior_root_crop(
        self,
        client,
        session,
        farms,
        base_game_farmlands,
        active_season,
        farm_crops,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test that re-purchasing a farmland creates its planned-season card
        with 'needs_plowing' set to True, because the farmland's card in the
        most recent earlier season had a root crop (Wheat).
        """
        farmland = next(farmland for farmland in base_game_farmlands if farmland.number == 1)

        season_update_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}"
            f"/farmlands/{farmland.number}"
        )
        client.put(season_update_url, json={"crop": "WHEAT"})
        client.post(f"{self.farmland_url(farm_id=farms[0].id, number=farmland.number)}/sell")

        planned_season = season_repository.create(
            farm_id=farms[0].id, number=2, status=SeasonStatus.PLANNED
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=farmland.number)}/purchase"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        planned_card = season_farmland_repository.get_by_season_and_farmland(
            planned_season.id, farmland.id
        )
        assert planned_card is not None
        assert planned_card.needs_plowing is True

    def test_purchase_farmland_does_not_duplicate_an_existing_card(
        self,
        client,
        session,
        farms,
        base_game_farmlands,
        active_season,
        season_farmland_repository,
    ):
        """
        Test that purchasing a farmland that already has a card in the active
        season (e.g. re-purchased after being sold) doesn't create a duplicate.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)
        existing_card = season_farmland_repository.create(
            season_id=active_season.id, farmland_id=unowned.id, notes="kept from before"
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/purchase"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        card = season_farmland_repository.get_by_season_and_farmland(active_season.id, unowned.id)
        assert card.id == existing_card.id
        assert card.notes == "kept from before"

    def test_sell_farmland_deletes_not_started_cards_but_keeps_history(
        self,
        client,
        session,
        farms,
        base_game_farmland,
        active_season,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test that selling a farmland deletes its 'not_started' cards in the
        active and planned seasons, but keeps cards with any progress (history).
        """
        planned_season = season_repository.create(
            farm_id=farms[0].id, number=2, status=SeasonStatus.PLANNED
        )
        planned_card = season_farmland_repository.create(
            season_id=planned_season.id, farmland_id=base_game_farmland.id
        )
        planned_card_id = planned_card.id

        active_card = season_farmland_repository.get_by_season_and_farmland(
            active_season.id, base_game_farmland.id
        )
        season_farmland_repository.update(active_card, notes="Sown already.")
        active_card_id = active_card.id

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)}/sell"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        remaining_active_card_ids = {
            card.id for card in season_farmland_repository.get_all_for_season(active_season.id)
        }
        remaining_planned_card_ids = {
            card.id for card in season_farmland_repository.get_all_for_season(planned_season.id)
        }

        # the active card had progress, so it's kept as history.
        assert active_card_id in remaining_active_card_ids
        # the planned card was still 'not_started', so it's deleted.
        assert planned_card_id not in remaining_planned_card_ids

    def test_get_farmland_history(
        self, client, session, farms, base_game_farmland, active_season, farm_crops
    ):
        """
        Test that a farmland's crop history returns its cards across seasons,
        newest first, including its crop and cover crop (as fruit types).
        """
        season_update_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}"
            f"/farmlands/{base_game_farmland.number}"
        )
        client.put(season_update_url, json={"crop": "WHEAT", "cover_crop": "OILSEEDRADISH"})

        result = client.get(
            f"{self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)}/history"
        )

        assert result.status_code == status.HTTP_200_OK
        assert len(result.json()) == 1
        assert result.json()[0]["season_number"] == active_season.number
        assert result.json()[0]["crop"] == "WHEAT"
        assert result.json()[0]["cover_crop"] == "OILSEEDRADISH"

    def test_get_farmland_history_for_a_farmland_with_no_cards_returns_empty_list(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that a farmland with no season cards returns an empty history list.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.get(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/history"
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == []

    def test_combine_farmlands_happy_path(
        self,
        client,
        session,
        db,
        farms,
        base_game_farmlands,
        active_season,
        season_repository,
        season_farmland_repository,
        general_board,
    ):
        """
        Test combining a farmland into a main farmland: the member's
        'combined_into_id' is set, its tasks are relinked onto the main
        farmland, its active/planned cards are deleted but its completed
        card is kept as history, and the response reflects the combined field.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)

        planned_season = season_repository.create(
            farm_id=farms[0].id, number=2, status=SeasonStatus.PLANNED
        )
        season_farmland_repository.create(season_id=planned_season.id, farmland_id=member.id)
        completed_season = season_repository.create(
            farm_id=farms[0].id, number=0, status=SeasonStatus.COMPLETED
        )
        completed_card = season_farmland_repository.create(
            season_id=completed_season.id, farmland_id=member.id
        )

        todo_column = next(column for column in general_board.columns if not column.is_done)
        task = TaskService(db).create_task(
            "Spray the member field",
            farm_id=farms[0].id,
            board_id=general_board.id,
            column_id=todo_column.id,
            farmland_id=member.id,
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        assert result.status_code == status.HTTP_200_OK
        body = result.json()
        assert body["number"] == main.number
        assert body["member_numbers"] == [member.number]
        assert body.get("combined_into_number") is None
        assert body["field_size_ha"] == pytest.approx(float(main.size_ha) + float(member.size_ha))

        db.refresh(member)
        assert member.combined_into_id == main.id

        db.refresh(task)
        assert task.farmland_id == main.id

        assert (
            season_farmland_repository.get_by_season_and_farmland(active_season.id, member.id)
            is None
        )
        assert (
            season_farmland_repository.get_by_season_and_farmland(planned_season.id, member.id)
            is None
        )
        kept_card = season_farmland_repository.get_by_season_and_farmland(
            completed_season.id, member.id
        )
        assert kept_card is not None
        assert kept_card.id == completed_card.id

    def test_combine_farmlands_adding_to_an_existing_group(
        self, client, session, farms, base_game_farmlands, farmland_repository
    ):
        """
        Test that a farmland can be added to a main farmland that already has members.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        first_member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        second_member = farmland_repository.create(
            farm_id=farms[0].id, number=4, size_ha=Decimal("5.0"), owned=True
        )

        first_result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [first_member.number]},
        )
        assert first_result.status_code == status.HTTP_200_OK

        second_result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [second_member.number]},
        )

        assert second_result.status_code == status.HTTP_200_OK
        assert second_result.json()["member_numbers"] == [
            first_member.number,
            second_member.number,
        ]

    def test_combine_farmlands_duplicates_are_deduplicated(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that duplicate farmland numbers in the combine request are de-duplicated.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number, member.number]},
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == [member.number]

    def test_combine_farmlands_with_unowned_main_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that combining using an unowned farmland as the main returns a 409.
        """
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)
        owned = next(farmland for farmland in base_game_farmlands if farmland.owned)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=unowned.number)}/combine",
            json={"farmland_numbers": [owned.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_a_main_that_is_itself_a_member_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that combining using a farmland that is already a member as the
        main farmland returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=member.number)}/combine",
            json={"farmland_numbers": [main.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_an_unowned_listed_farmland_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that combining in an unowned farmland returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [unowned.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_a_listed_farmland_already_a_member_returns_409(
        self, client, session, farms, base_game_farmlands, farmland_repository
    ):
        """
        Test that combining in a farmland that's already a member of another
        group returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        other_main = farmland_repository.create(
            farm_id=farms[0].id, number=4, size_ha=Decimal("5.0"), owned=True
        )
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=other_main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_a_listed_farmland_that_has_members_returns_409(
        self, client, session, farms, base_game_farmlands, farmland_repository
    ):
        """
        Test that combining in a farmland that is itself a main farmland with
        members returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        other_main = farmland_repository.create(
            farm_id=farms[0].id, number=4, size_ha=Decimal("5.0"), owned=True
        )
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=other_main.number)}/combine",
            json={"farmland_numbers": [main.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_including_the_main_itself_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that listing the main farmland's own number in the combine
        request returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [main.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_combine_farmlands_with_an_unknown_number_returns_404(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that combining in a farmland number that doesn't exist returns a 404.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [9999]},
        )

        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_combine_farmlands_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository
    ):
        """
        Test that combining farmlands on a different user's farm returns a 403.
        """
        other_farm = farm_repository.create(
            name="someone else's farm",
            description="description",
            map_name="map",
            owner_id=uuid4(),
        )

        result = client.post(
            f"{self.farmland_url(farm_id=other_farm.id, number=1)}/combine",
            json={"farmland_numbers": [2]},
        )

        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_uncombine_a_single_member_creates_fresh_cards(
        self,
        client,
        session,
        farms,
        base_game_farmlands,
        active_season,
        season_repository,
        season_farmland_repository,
    ):
        """
        Test uncombining a single member: its 'combined_into_id' is cleared
        and fresh empty cards are created for it in the active and planned seasons.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        planned_season = season_repository.create(
            farm_id=farms[0].id, number=2, status=SeasonStatus.PLANNED
        )

        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/uncombine",
            json={"farmland_numbers": [member.number]},
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == []

        active_card = season_farmland_repository.get_by_season_and_farmland(
            active_season.id, member.id
        )
        planned_card = season_farmland_repository.get_by_season_and_farmland(
            planned_season.id, member.id
        )
        assert active_card is not None
        assert planned_card is not None

    def test_uncombine_with_no_body_splits_the_whole_group(
        self, client, session, farms, base_game_farmlands, farmland_repository
    ):
        """
        Test that uncombining with no body splits the whole group.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        other_member = farmland_repository.create(
            farm_id=farms[0].id, number=4, size_ha=Decimal("5.0"), owned=True
        )
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number, other_member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/uncombine"
        )

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["member_numbers"] == []

    def test_uncombine_a_farmland_with_no_members_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that uncombining a farmland that has no members returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/uncombine"
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_uncombine_an_unknown_member_number_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that uncombining a number that isn't a member of this group returns a 409.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/uncombine",
            json={"farmland_numbers": [unowned.number]},
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_sell_a_main_farmland_with_members_returns_409(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that selling a farmland with members returns a 409 asking to uncombine first.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/sell")

        assert result.status_code == status.HTTP_409_CONFLICT
        assert "Uncombine first" in result.json()["detail"]

    def test_sell_a_member_farmland_returns_409(self, client, session, farms, base_game_farmlands):
        """
        Test that selling a farmland that is a member returns a 409 asking to uncombine first.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        result = client.post(f"{self.farmland_url(farm_id=farms[0].id, number=member.number)}/sell")

        assert result.status_code == status.HTTP_409_CONFLICT
        assert "Uncombine first" in result.json()["detail"]

    def test_field_size_ha_and_field_soil_types_hand_calculation(
        self, db, farms, base_game_farmlands, farmland_repository
    ):
        """
        Test 'field_size_ha' and 'field_soil_types' against a hand calculation:
        farmland 1 (15.0ha, 100% loam) combined with farmland 2 (20.0ha, 100%
        sandy_loam) and a farmland with no soil data at all (5.0ha), which is
        ignored for the soil split but still counted for the field size.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        no_soil_member = farmland_repository.create(
            farm_id=farms[0].id, number=4, size_ha=Decimal("5.0"), owned=True, soil_types=None
        )

        farmland_repository.update(member, combined_into_id=main.id)
        farmland_repository.update(no_soil_member, combined_into_id=main.id)

        main = farmland_repository.get_farmland_by_number(main.number, farms[0].id)

        assert main.field_size_ha == pytest.approx(40.0)
        assert main.field_soil_types == pytest.approx(
            {"loam": 100 * 15 / 35, "sandy_loam": 100 * 20 / 35}
        )

    def test_field_soil_types_is_none_when_group_has_no_soil_data(
        self, db, farms, farmland_repository
    ):
        """
        Test that 'field_soil_types' is None when neither the main farmland
        nor any of its members have soil data.
        """
        main = farmland_repository.create(
            farm_id=farms[0].id, number=101, size_ha=Decimal("10.0"), owned=True, soil_types=None
        )
        member = farmland_repository.create(
            farm_id=farms[0].id, number=102, size_ha=Decimal("5.0"), owned=True, soil_types=None
        )
        farmland_repository.update(member, combined_into_id=main.id)

        main = farmland_repository.get_farmland_by_number(main.number, farms[0].id)

        assert main.field_soil_types is None

    def test_get_farmland_response_includes_combine_fields(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that the farmland response includes 'combined_into_number',
        'member_numbers', 'field_size_ha' and 'field_soil_types'.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        main_result = client.get(self.farmland_url(farm_id=farms[0].id, number=main.number))
        assert main_result.json().get("combined_into_number") is None
        assert main_result.json()["member_numbers"] == [member.number]
        assert main_result.json()["field_size_ha"] == pytest.approx(35.0)

        member_result = client.get(self.farmland_url(farm_id=farms[0].id, number=member.number))
        assert member_result.json()["combined_into_number"] == main.number
        assert member_result.json()["member_numbers"] == []
        assert member_result.json()["field_size_ha"] == pytest.approx(20.0)

    def test_field_outline_is_only_set_on_a_main_farmland_with_members(
        self, client, session, farms, base_game_farmlands
    ):
        """
        Test that only a main farmland with members has a 'field_outline',
        and a non-combined farmland doesn't.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        unowned = next(farmland for farmland in base_game_farmlands if not farmland.owned)

        client.post(
            f"{self.farmland_url(farm_id=farms[0].id, number=main.number)}/combine",
            json={"farmland_numbers": [member.number]},
        )

        main_result = client.get(self.farmland_url(farm_id=farms[0].id, number=main.number))
        field_outline = main_result.json()["field_outline"]
        assert isinstance(field_outline, list)
        assert len(field_outline) >= 1

        unowned_result = client.get(self.farmland_url(farm_id=farms[0].id, number=unowned.number))
        assert "field_outline" not in unowned_result.json()
