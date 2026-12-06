"""
Unit Tests for the Farmland API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import SeasonFarmlandStage, SeasonStatus
from src.api.core.repositories import FarmRepository, SeasonFarmlandRepository, SeasonRepository
from src.api.services.farmland_service import FarmlandService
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
        season_farmland_repository.update(active_card, stage=SeasonFarmlandStage.SOWN)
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
        self, client, session, farms, base_game_farmland, active_season, mock_crop_data
    ):
        """
        Test that a farmland's crop history returns its cards across seasons,
        newest first.
        """
        season_update_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}"
            f"/farmlands/{base_game_farmland.number}"
        )
        client.put(season_update_url, json={"crop": "Wheat", "stage": "sown"})

        result = client.get(
            f"{self.farmland_url(farm_id=farms[0].id, number=base_game_farmland.number)}/history"
        )

        assert result.status_code == status.HTTP_200_OK
        assert len(result.json()) == 1
        assert result.json()[0]["season_number"] == active_season.number
        assert result.json()[0]["crop"] == "Wheat"
        assert result.json()[0]["stage"] == "sown"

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
