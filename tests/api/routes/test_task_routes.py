"""
Unit Tests for the Farm API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.core.schema.tasks.tasks import TaskResponse, TasksResponse
from src.api.services.tasks_service import TaskService
from src.config import settings


@pytest.mark.usefixtures("client", "session")
class TestTaskRoutes:
    @staticmethod
    def task_url(
        farm_id: UUID,
        filter_by: str | None = "",
        task_id: UUID | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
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

        query = f"?{'&'.join(f'{key}={value}' for key, value in query_params.items())}"
        query = query if query_params else ""

        return f"{settings.API_V1_STR}/farms/{farm_id}/tasks{task_id_path}{query}"

    @pytest.mark.parametrize("filter", ["none", "complete", "incomplete"])
    def test_get_tasks_by_filters(self, db, client, session, farm, filter):
        """
        Test that tasks can be retrieved from the endpoint and filtered.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        :param filter: Filter parameter.
        """
        task_service = TaskService(db)
        tasks = task_service.get_tasks(farm, filter_by=filter)
        result = client.get(self.task_url(farm_id=farm.id, filter_by=filter))

        expected_task_json = TasksResponse(tasks=tasks, count=len(tasks)).model_dump(mode="json")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == len(tasks)
        assert result.json() == expected_task_json

    def test_create_task(self, db, client, session, farm):
        """
        Test that a POST request to the task endpoint creates a new task.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": "New Task Content", "completed": False}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        task_service = TaskService(db)
        task = task_service.get_task_by_id(UUID(result.json()["id"]))

        expected_task_json = TaskResponse(**task.to_dict()).model_dump(mode="json")

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json() == expected_task_json

    def test_create_task_endpoint_returns_bad_request_when_too_long(self, client, session, farm):
        """
        Test that a POST request to the task endpoint with a content greater than 280 characters
        returns a 400 bad request error.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": ("A" * 281), "completed": False}

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert result.json() == {"detail": "String should have at most 280 characters"}

    def test_update_task(self, client, session, farm, tasks):
        """
        Test that a PUT request to the task endpoint updates it.
        :param client: FastAPI test client
        :param session: the user's session
        :param farm: Farm Fixture.
        """
        payload = {"content": "updated task content", "completed": True}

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
        payload = {"content": ("A" * 281), "completed": False}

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
        assert TaskResponse(**task.to_dict()).model_dump(mode="json") == result.json()

    def test_create_task_with_farmland_and_season(
        self, client, session, farm, base_game_farmland, active_season
    ):
        """
        Test that a task can be created with a farmland_id and season_id
        belonging to the same farm.
        """
        payload = {
            "content": "Spray the top field",
            "completed": False,
            "farmland_id": str(base_game_farmland.id),
            "season_id": str(active_season.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["farmland_id"] == str(base_game_farmland.id)
        assert result.json()["season_id"] == str(active_season.id)

    def test_create_task_with_unknown_farmland_id_returns_404(self, client, session, farm):
        """
        Test that creating a task with a farmland_id that doesn't exist returns a 404.
        """
        payload = {
            "content": "Spray the top field",
            "completed": False,
            "farmland_id": str(uuid4()),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_create_task_with_farmland_from_a_different_farm_returns_422(
        self, client, session, farm, precision_farming_farmland
    ):
        """
        Test that creating a task with a farmland_id belonging to a different
        farm returns a 422.
        """
        payload = {
            "content": "Spray the top field",
            "completed": False,
            "farmland_id": str(precision_farming_farmland.id),
        }

        result = client.post(self.task_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_task_with_unknown_season_id_returns_404(self, client, session, farm):
        """
        Test that creating a task with a season_id that doesn't exist returns a 404.
        """
        payload = {
            "content": "Spray the top field",
            "completed": False,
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
