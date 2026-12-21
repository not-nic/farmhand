"""
Unit Tests for the Farm API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.core.repositories import FarmlandRepository
from src.api.core.schema.tasks.tasks import TaskResponse, TasksResponse
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService


@pytest.mark.usefixtures("client", "session")
class TestTaskRoutes:
    @pytest.fixture
    def farmland_repository(self, db):
        """
        Farmland Repository Instance fixture.
        :param db: database session fixture.
        :return: farmland repository instance.
        """
        return FarmlandRepository(db)

    @staticmethod
    def task_url(
        farm_id: UUID,
        filter_by: str | None = "",
        task_id: UUID | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
        board_id: UUID | None = None,
        suffix: str = "",
    ):
        """task url util method"""
        task_id_path = f"/{task_id}" if task_id else ""

        query_params = {}
        if filter_by:
            query_params["filter_by"] = filter_by
        if farmland_id:
            query_params["farmland_id"] = str(farmland_id)
        if season_id:
            query_params["season_id"] = str(season_id)
        if board_id:
            query_params["board_id"] = str(board_id)

        query = f"?{'&'.join(f'{key}={value}' for key, value in query_params.items())}"
        query = query if query_params else ""

        return f"{settings.API_V1_STR}/farms/{farm_id}/tasks{task_id_path}{suffix}{query}"

    @pytest.mark.parametrize("filter", ["none", "complete", "incomplete"])
    async def test_get_tasks_by_filters(self, db, client, session, farm, tasks, filter):
        """
        Test that tasks can be retrieved from the endpoint and filtered.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        :param filter: Filter parameter.
        """
        task_service = TaskService(db)
        expected_tasks = await task_service.get_tasks(farm, filter_by=filter)
        result = client.get(self.task_url(farm_id=farm.id, filter_by=filter))

        expected_task_json = TasksResponse(
            tasks=[TaskResponse.model_validate(task) for task in expected_tasks],
            count=len(expected_tasks),
        ).model_dump(mode="json")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(expected_tasks)
        assert result.json() == expected_task_json

    async def test_create_task(self, db, client, session, farm, general_board):
        """
        Test that a POST request to the task endpoint creates a new task.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": "New Task Content", "board_id": str(general_board.id)}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        task_service = TaskService(db)
        task = await task_service.get_task_by_id(UUID(result.json()["id"]))

        expected_task_json = TaskResponse.model_validate(task).model_dump(mode="json")

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json() == expected_task_json
        assert result.json()["board_id"] == str(general_board.id)
        assert result.json()["column_id"] == str(general_board.columns[0].id)
        assert result.json()["completed"] is False

    def test_create_task_in_a_specific_column(self, db, client, session, farm, general_board):
        """
        Test that a task can be created directly in a given column.
        """
        done_column = next(column for column in general_board.columns if column.is_done)
        payload = {
            "content": "New Task Content",
            "board_id": str(general_board.id),
            "column_id": str(done_column.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["column_id"] == str(done_column.id)
        assert result.json()["completed"] is True

    def test_create_task_endpoint_returns_bad_request_when_too_long(
        self, client, session, farm, general_board
    ):
        """
        Test that a POST request to the task endpoint with a content greater than 280 characters
        returns a 400 bad request error.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": ("A" * 281), "board_id": str(general_board.id)}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert result.json() == {"detail": "String should have at most 280 characters"}

    def test_create_task_with_unknown_board_returns_404(self, client, session, farm):
        """
        Test that creating a task with a board_id that doesn't exist returns a 404.
        """
        payload = {"content": "Some task content", "board_id": str(uuid4())}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_404_NOT_FOUND

    async def test_create_task_with_a_board_from_a_different_farm_returns_422(
        self, client, session, farm, farms, db
    ):
        """
        Test that creating a task with a board belonging to a different farm returns a 422.
        """
        other_board = (await TaskBoardService(db).get_boards(farms[1].id))[0]
        payload = {"content": "Some task content", "board_id": str(other_board.id)}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_update_task(self, client, session, farm, tasks):
        """
        Test that a PATCH request to the task endpoint updates it.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": "updated task content"}

        task_id = tasks[0].id
        result = client.patch(self.task_url(farm_id=farm.id, task_id=task_id), json=payload)
        assert result.status_code == status.HTTP_204_NO_CONTENT

    def test_update_task_endpoint_returns_bad_request_when_too_long(
        self, client, session, farm, tasks
    ):
        """
        Test that a PUT request to the task endpoint with a content greater than 280 characters
        returns a 400 bad request error.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        payload = {"content": ("A" * 281)}

        task_id = tasks[0].id

        result = client.patch(self.task_url(farm_id=farm.id, task_id=task_id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert result.json() == {"detail": "String should have at most 280 characters"}

    def test_delete_task(self, client, session, farm, tasks):
        """
        Test that a POST request to the task endpoint creates a new task.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        task_id = tasks[0].id
        result = client.delete(self.task_url(farm_id=farm.id, task_id=task_id))
        assert result.status_code == status.HTTP_204_NO_CONTENT

    def test_get_task_by_id(self, client, session, farm, tasks):
        """
        Test that a task can be retrieved by its ID.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        task = tasks[0]
        result = client.get(self.task_url(farm_id=farm.id, task_id=task.id))

        assert result.status_code == status.HTTP_200_OK
        assert TaskResponse.model_validate(task).model_dump(mode="json") == result.json()

    def test_create_task_with_farmland_and_season(
        self, client, session, farm, general_board, base_game_farmland, active_season
    ):
        """
        Test that a task can be created with a farmland_id and season_id
        belonging to the same farm.
        """
        payload = {
            "content": "Spray the top field",
            "board_id": str(general_board.id),
            "farmland_id": str(base_game_farmland.id),
            "season_id": str(active_season.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["farmland_id"] == str(base_game_farmland.id)
        assert result.json()["season_id"] == str(active_season.id)

    def test_create_task_with_unknown_farmland_id_returns_404(
        self, client, session, farm, general_board
    ):
        """
        Test that creating a task with a farmland_id that doesn't exist returns a 404.
        """
        payload = {
            "content": "Spray the top field",
            "board_id": str(general_board.id),
            "farmland_id": str(uuid4()),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_create_task_with_farmland_from_a_different_farm_returns_422(
        self, client, session, farm, general_board, precision_farming_farmland
    ):
        """
        Test that creating a task with a farmland_id belonging to a different
        farm returns a 422.
        """
        payload = {
            "content": "Spray the top field",
            "board_id": str(general_board.id),
            "farmland_id": str(precision_farming_farmland.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_task_with_unknown_season_id_returns_404(
        self, client, session, farm, general_board
    ):
        """
        Test that creating a task with a season_id that doesn't exist returns a 404.
        """
        payload = {
            "content": "Spray the top field",
            "board_id": str(general_board.id),
            "season_id": str(uuid4()),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_update_task_with_farmland_id(self, client, session, farm, tasks, base_game_farmland):
        """
        Test that a task can be updated with a farmland_id belonging to the same farm.
        """
        task_id = tasks[0].id
        payload = {"farmland_id": str(base_game_farmland.id)}

        result = client.patch(self.task_url(farm_id=farm.id, task_id=task_id), json=payload)
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.task_url(farm_id=farm.id, task_id=task_id))
        assert get_result.json()["farmland_id"] == str(base_game_farmland.id)

    def test_update_task_with_farmland_from_a_different_farm_returns_422(
        self, client, session, farm, tasks, precision_farming_farmland
    ):
        """
        Test that updating a task with a farmland_id belonging to a different
        farm returns a 422.
        """
        task_id = tasks[0].id
        payload = {"farmland_id": str(precision_farming_farmland.id)}

        result = client.patch(self.task_url(farm_id=farm.id, task_id=task_id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_get_tasks_filtered_by_farmland_id(
        self, client, session, farm, tasks, base_game_farmland
    ):
        """
        Test that the 'farmland_id' query filters the task list.
        """
        task_id = tasks[0].id
        client.patch(
            self.task_url(farm_id=farm.id, task_id=task_id),
            json={"farmland_id": str(base_game_farmland.id)},
        )

        result = client.get(self.task_url(farm_id=farm.id, farmland_id=base_game_farmland.id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 1
        assert result.json()["tasks"][0]["id"] == str(task_id)

    def test_get_tasks_filtered_by_board_id(self, client, session, farm, tasks, general_board):
        """
        Test that the 'board_id' query filters the task list.
        """
        result = client.get(self.task_url(farm_id=farm.id, board_id=general_board.id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(tasks)

    def test_move_task_to_a_different_column(self, client, session, farm, tasks, general_board):
        """
        Test that a task can be moved to a different column and position.
        """
        done_column = next(column for column in general_board.columns if column.is_done)
        task_id = tasks[0].id

        result = client.post(
            self.task_url(farm_id=farm.id, task_id=task_id, suffix="/move"),
            json={"column_id": str(done_column.id), "position": 0},
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.task_url(farm_id=farm.id, task_id=task_id))
        assert get_result.json()["column_id"] == str(done_column.id)
        assert get_result.json()["position"] == 0
        assert get_result.json()["completed"] is True

    def test_move_task_to_unknown_column_returns_404(self, client, session, farm, tasks):
        """
        Test that moving a task to a column that doesn't exist returns a 404.
        """
        task_id = tasks[0].id

        result = client.post(
            self.task_url(farm_id=farm.id, task_id=task_id, suffix="/move"),
            json={"column_id": str(uuid4()), "position": 0},
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_move_task_to_a_column_on_a_different_board_returns_422(
        self, client, session, farm, tasks, fieldwork_board
    ):
        """
        Test that moving a task to a column on a different board returns a 422.
        """
        task_id = tasks[0].id

        result = client.post(
            self.task_url(farm_id=farm.id, task_id=task_id, suffix="/move"),
            json={"column_id": str(fieldwork_board.columns[0].id), "position": 0},
        )
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_create_task_with_a_member_farmland_id_returns_422(
        self, client, session, farm, general_board, base_game_farmlands, farmland_repository
    ):
        """
        Test that creating a task with a farmland_id that's a member of a
        combined field returns a 422.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        payload = {
            "content": "Spray the member field",
            "board_id": str(general_board.id),
            "farmland_id": str(member.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_update_task_with_a_member_farmland_id_returns_422(
        self, client, session, farm, tasks, base_game_farmlands, farmland_repository
    ):
        """
        Test that updating a task with a farmland_id that's a member of a
        combined field returns a 422.
        """
        main = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        member = next(farmland for farmland in base_game_farmlands if farmland.number == 2)
        await farmland_repository.update(member, combined_into_id=main.id)

        task_id = tasks[0].id
        payload = {"farmland_id": str(member.id)}

        result = client.patch(self.task_url(farm_id=farm.id, task_id=task_id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
