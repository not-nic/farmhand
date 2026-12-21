"""
Unit Tests for the Task Board API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import TaskBoardKind
from src.api.core.config import settings
from src.api.core.repositories import FarmRepository
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService
from tests.conftest import UNIT_TESTING_USER


@pytest.mark.usefixtures("client", "session")
class TestBoardRoutes:
    @staticmethod
    def boards_url(farm_id: UUID, board_id: UUID | None = None, suffix: str = "") -> str:
        """board url util method"""
        board_id_path = f"/{board_id}" if board_id else ""
        return f"{settings.API_V1_STR}/farms/{farm_id}/boards{board_id_path}{suffix}"

    @pytest.fixture
    def farm_repository(self, db):
        """Farm Repository Instance fixture."""
        return FarmRepository(db)

    def test_get_boards_seeded_on_farm_creation(self, client, session, farm):
        """
        Test that a farm's two default boards (and their columns) are returned,
        ordered by position.
        """
        result = client.get(self.boards_url(farm_id=farm.id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["count"] == 2

        general, fieldwork = result.json()["boards"]
        assert general["kind"] == "general"
        assert [column["name"] for column in general["columns"]] == [
            "To do",
            "In progress",
            "Done",
        ]
        assert general["columns"][-1]["is_done"] is True

        assert fieldwork["kind"] == "fieldwork"
        assert [column["name"] for column in fieldwork["columns"]] == [
            "Not started",
            "Cover crop",
            "Slurry / manure",
            "Cultivated",
            "Sown",
            "Fertilised",
            "Sprayed",
            "Harvested",
        ]
        assert fieldwork["columns"][-1]["is_done"] is True

    async def test_get_boards_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository
    ):
        """
        Test that getting boards for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm", description="d", map_name="map", owner_id=uuid4()
        )
        result = client.get(self.boards_url(farm_id=other_farm.id))

        assert result.status_code == status.HTTP_403_FORBIDDEN
        assert result.json() == {
            "detail": f"{UNIT_TESTING_USER} does not have access to this farm."
        }

    def test_create_board(self, client, session, farm):
        """
        Test that a new board and its columns are created together, with the
        columns kept in order and their 'is_done' values preserved.
        """
        payload = {
            "name": "Maintenance",
            "kind": "general",
            "columns": [
                {"name": "To do"},
                {"name": "In progress"},
                {"name": "Done", "is_done": True},
            ],
        }
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["name"] == "Maintenance"
        assert result.json()["position"] == 2

        columns = result.json()["columns"]
        assert [column["name"] for column in columns] == ["To do", "In progress", "Done"]
        assert [column["position"] for column in columns] == [0, 1, 2]
        assert [column["is_done"] for column in columns] == [False, False, True]

    async def test_create_board_for_a_different_users_farm_returns_403(
        self, client, session, farm_repository
    ):
        """
        Test that creating a board for a farm owned by a different user returns a 403.
        """
        other_farm = await farm_repository.create(
            name="someone else's farm", description="d", map_name="map", owner_id=uuid4()
        )
        payload = {"name": "Maintenance", "kind": "general", "columns": [{"name": "To do"}]}
        result = client.post(self.boards_url(farm_id=other_farm.id), json=payload)

        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_create_board_for_a_farm_that_does_not_exist_returns_404(self, client, session):
        """
        Test that creating a board for a farm that doesn't exist returns a 404.
        """
        payload = {"name": "Maintenance", "kind": "general", "columns": [{"name": "To do"}]}
        result = client.post(
            self.boards_url(farm_id=UUID("f5a22bb2-d768-4cbd-a684-4826670d452f")), json=payload
        )

        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_create_board_with_no_columns_returns_422(self, client, session, farm):
        """
        Test that creating a board with an empty 'columns' list returns a 422.
        """
        payload = {"name": "Maintenance", "kind": "general", "columns": []}
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_board_with_too_many_columns_returns_422(self, client, session, farm):
        """
        Test that creating a board with more than 20 columns returns a 422.
        """
        payload = {
            "name": "Maintenance",
            "kind": "general",
            "columns": [{"name": f"Column {i}"} for i in range(21)],
        }
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_board_with_a_blank_name_returns_422(self, client, session, farm):
        """
        Test that creating a board with a blank name returns a 422.
        """
        payload = {"name": "   ", "kind": "general", "columns": [{"name": "To do"}]}
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_create_board_with_a_blank_column_name_returns_422(self, client, session, farm):
        """
        Test that creating a board with a blank column name returns a 422.
        """
        payload = {"name": "Maintenance", "kind": "general", "columns": [{"name": "   "}]}
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_get_board_detail(self, client, session, farm, general_board, tasks):
        """
        Test that a single board's columns and tasks can be retrieved.
        """
        result = client.get(self.boards_url(farm_id=farm.id, board_id=general_board.id))

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["id"] == str(general_board.id)
        assert len(result.json()["tasks"]) == len(tasks)

    async def test_get_board_detail_filtered_by_farmland_id(
        self, client, session, farm, db, general_board, base_game_farmland
    ):
        """
        Test that the board detail's tasks can be filtered by farmland_id.
        """
        task_service = TaskService(db)
        todo_column = next(column for column in general_board.columns if not column.is_done)

        await task_service.create_task(
            "Linked task",
            farm_id=farm.id,
            board_id=general_board.id,
            column_id=todo_column.id,
            farmland_id=base_game_farmland.id,
        )
        await task_service.create_task(
            "Unlinked task", farm_id=farm.id, board_id=general_board.id, column_id=todo_column.id
        )

        result = client.get(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}"
            f"?farmland_id={base_game_farmland.id}"
        )

        assert result.status_code == status.HTTP_200_OK
        assert len(result.json()["tasks"]) == 1
        assert result.json()["tasks"][0]["content"] == "Linked task"

    async def test_get_board_for_a_different_farm_returns_403(
        self, client, session, farm, farms, db
    ):
        """
        Test that a board can't be fetched through a different farm's id.
        """
        other_board = (await TaskBoardService(db).get_boards(farms[1].id))[0]

        result = client.get(self.boards_url(farm_id=farm.id, board_id=other_board.id))
        assert result.status_code == status.HTTP_403_FORBIDDEN

    def test_update_board(self, client, session, farm, general_board):
        """
        Test that a board can be renamed.
        """
        payload = {"name": "Renamed board"}
        result = client.patch(
            self.boards_url(farm_id=farm.id, board_id=general_board.id), json=payload
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        assert get_result.json()["name"] == "Renamed board"

    def test_delete_board(self, client, session, farm, general_board):
        """
        Test that a board can be deleted when the farm has more than one.
        """
        result = client.delete(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        assert result.status_code == status.HTTP_204_NO_CONTENT

    def test_delete_last_board_succeeds(self, client, session, farm, general_board):
        """
        Test that deleting a farm's last board succeeds, leaving it with none.
        """
        boards = client.get(self.boards_url(farm_id=farm.id)).json()["boards"]
        for board in boards:
            if board["id"] != str(general_board.id):
                client.delete(self.boards_url(farm_id=farm.id, board_id=board["id"]))

        result = client.delete(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.boards_url(farm_id=farm.id))
        assert get_result.json()["count"] == 0

    def test_create_column(self, client, session, farm, general_board):
        """
        Test that a new column can be created on a board.
        """
        payload = {"name": "Blocked", "is_done": False}
        result = client.post(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}/columns", json=payload
        )

        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["name"] == "Blocked"
        assert result.json()["board_id"] == str(general_board.id)
        assert result.json()["position"] == 3

    def test_update_column(self, client, session, farm, general_board):
        """
        Test that a column can be renamed and its 'is_done' flag updated.
        """
        column = general_board.columns[0]
        payload = {"name": "Backlog", "is_done": True}

        result = client.patch(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}/columns/{column.id}",
            json=payload,
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        updated = next(c for c in get_result.json()["columns"] if c["id"] == str(column.id))
        assert updated["name"] == "Backlog"
        assert updated["is_done"] is True

    def test_reorder_columns(self, client, session, farm, general_board):
        """
        Test that a board's columns can be reordered.
        """
        column_ids = [str(column.id) for column in general_board.columns]
        new_order = list(reversed(column_ids))

        result = client.put(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}/columns/order",
            json={"column_ids": new_order},
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        get_result = client.get(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        assert [column["id"] for column in get_result.json()["columns"]] == new_order

    def test_reorder_columns_with_a_mismatched_set_returns_422(
        self, client, session, farm, general_board
    ):
        """
        Test that reordering with a column id set that doesn't match the
        board's columns returns a 422.
        """
        result = client.put(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}/columns/order",
            json={"column_ids": [str(uuid4())]},
        )
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_delete_column_without_tasks(self, client, session, farm, general_board):
        """
        Test that an empty column can be deleted outright.
        """
        column = next(column for column in general_board.columns if column.is_done)

        result = client.delete(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}/columns/{column.id}"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

    def test_delete_column_with_tasks_returns_409_without_move_to(
        self, client, session, farm, general_board, tasks
    ):
        """
        Test that deleting a column with tasks returns a 409 without 'move_to'.
        """
        todo_column = next(column for column in general_board.columns if not column.is_done)

        result = client.delete(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}"
            f"/columns/{todo_column.id}"
        )
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_delete_column_with_tasks_and_move_to_moves_them(
        self, client, session, farm, general_board, tasks
    ):
        """
        Test that deleting a column with tasks and a 'move_to' moves them there first.
        """
        todo_column = next(column for column in general_board.columns if not column.is_done)
        done_column = next(column for column in general_board.columns if column.is_done)
        moved_task_ids = {task.id for task in tasks if task.column_id == todo_column.id}

        result = client.delete(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}"
            f"/columns/{todo_column.id}?move_to={done_column.id}"
        )
        assert result.status_code == status.HTTP_204_NO_CONTENT

        board_result = client.get(self.boards_url(farm_id=farm.id, board_id=general_board.id))
        remaining_task_ids = {UUID(task["id"]) for task in board_result.json()["tasks"]}
        assert moved_task_ids <= remaining_task_ids
        assert all(
            task["column_id"] == str(done_column.id)
            for task in board_result.json()["tasks"]
            if UUID(task["id"]) in moved_task_ids
        )

    def test_delete_column_with_unknown_move_to_returns_404(
        self, client, session, farm, general_board, tasks
    ):
        """
        Test that deleting a column with an unknown 'move_to' returns a 404.
        """
        todo_column = next(column for column in general_board.columns if not column.is_done)

        result = client.delete(
            f"{self.boards_url(farm_id=farm.id, board_id=general_board.id)}"
            f"/columns/{todo_column.id}?move_to={uuid4()}"
        )
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_create_board_default_kind_is_general(self, client, session, farm):
        """
        Test that creating a board without a 'kind' defaults to 'general'.
        """
        payload = {"name": "Untitled", "columns": [{"name": "To do"}]}
        result = client.post(self.boards_url(farm_id=farm.id), json=payload)
        assert result.status_code == status.HTTP_201_CREATED
        assert result.json()["kind"] == TaskBoardKind.GENERAL.value
