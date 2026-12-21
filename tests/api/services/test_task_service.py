"""
Task Service unit tests
"""

import copy
from uuid import UUID, uuid4

import pytest

from src.api.core.repositories import TaskRepository
from src.api.exceptions.task_exceptions import (
    TaskReferenceMismatchError,
    TaskReferenceNotFoundError,
)
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService


@pytest.mark.usefixtures("db", "unit_test_user", "tasks")
class TestTaskService:
    @pytest.fixture
    def todo_column_id(self, general_board):
        """The 'To do' column id on the farm's General board."""
        return next(column for column in general_board.columns if not column.is_done).id

    @pytest.fixture
    def done_column_id(self, general_board):
        """The 'Done' column id on the farm's General board."""
        return next(column for column in general_board.columns if column.is_done).id

    async def test_create_task(self, db, farm, general_board, todo_column_id):
        """
        Test that a task can be created and when retrieved
        it is the same as the created task.
        :param farm: Farm Fixture.
        """
        task_service = TaskService(db)
        new_task = await task_service.create_task(
            "new task data", farm_id=farm.id, board_id=general_board.id
        )
        task_repository = TaskRepository(db)
        db_task = await task_repository.get_by_id(new_task.id)

        assert new_task is db_task
        assert db_task.column_id == todo_column_id
        assert db_task.completed is False

    async def test_create_task_defaults_to_the_boards_first_column(self, db, farm, general_board):
        """
        Test that a task without a column_id is placed in the board's first column.
        """
        task_service = TaskService(db)
        task = await task_service.create_task(
            "new task data", farm_id=farm.id, board_id=general_board.id
        )

        assert task.column_id == general_board.columns[0].id

    async def test_create_task_appends_to_the_end_of_the_column(
        self, db, farm, general_board, todo_column_id, tasks
    ):
        """
        Test that a new task is placed at the end of its column.
        """
        task_service = TaskService(db)
        existing = [task for task in tasks if task.column_id == todo_column_id]

        new_task = await task_service.create_task(
            "new task data", farm_id=farm.id, board_id=general_board.id, column_id=todo_column_id
        )

        assert new_task.position == len(existing)

    async def test_create_task_with_too_much_content(self, db, farm, general_board):
        """
        Test that a ValueError is raised when a task's content is > MAX_TASK_LENGTH
        :param farm: Farm Fixture.
        """
        with pytest.raises(ValueError, match="Tasks must be shorter than '280' characters."):
            task_service = TaskService(db)
            await task_service.create_task(
                content=("A" * 281), farm_id=farm.id, board_id=general_board.id
            )

    async def test_create_task_with_unknown_board_id_raises_not_found(self, db, farm):
        """
        Test that creating a task with a board_id that doesn't exist raises
        TaskReferenceNotFoundError.
        """
        task_service = TaskService(db)
        with pytest.raises(TaskReferenceNotFoundError):
            await task_service.create_task("new task data", farm_id=farm.id, board_id=uuid4())

    async def test_create_task_with_a_board_from_a_different_farm_raises_mismatch(self, db, farms):
        """
        Test that creating a task with a board belonging to a different farm
        raises TaskReferenceMismatchError.
        """
        other_farm_boards = await TaskBoardService(db).get_boards(farms[1].id)

        task_service = TaskService(db)
        with pytest.raises(TaskReferenceMismatchError):
            await task_service.create_task(
                "new task data", farm_id=farms[0].id, board_id=other_farm_boards[0].id
            )

    async def test_get_tasks(self, db, farm, general_board, todo_column_id, tasks):
        """
        Test that multiple tasks can be retrieved, and tasks belonging to a
        different farm aren't included.
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        task_service = TaskService(db)

        other_farm_id = UUID("3ba72831-2faa-4fae-87b2-6a4cbab16b34")
        await task_service.task_repository.create(
            content="different farm task",
            farm_id=other_farm_id,
            board_id=general_board.id,
            column_id=todo_column_id,
            position=99,
        )

        result = await task_service.get_tasks(farm)

        assert len(result) == 3
        assert all(task.farm_id != other_farm_id for task in result)

    async def test_filter_complete_tasks(self, db, farm, tasks):
        """
        Test that multiple tasks can be retrieved and filtered to only 'complete' tasks.
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        task_service = TaskService(db)
        tasks = await task_service.get_tasks(farm, filter_by="complete")
        assert len(tasks) == 1

    async def test_filter_incomplete_tasks(self, db, farm, tasks):
        """
        Test that multiple tasks can be retrieved and filtered to only 'incomplete' tasks.
        :param farm: Farm Fixture.
        :param tasks: Tasks Fixture.
        """
        task_service = TaskService(db)
        tasks = await task_service.get_tasks(farm, filter_by="incomplete")
        assert len(tasks) == 2

    async def test_get_tasks_filtered_by_board_id(self, db, farm, tasks, general_board):
        """
        Test that tasks can be filtered by board_id.
        """
        task_service = TaskService(db)
        result = await task_service.get_tasks(farm, board_id=general_board.id)
        assert len(result) == 3

    async def test_get_task_by_id(self, db, farm, general_board):
        """
        Test getting a task by its ID.
        :param farm: Farm Fixture.
        :return:
        """
        task_service = TaskService(db)
        task = await task_service.create_task(
            "new task data", farm_id=farm.id, board_id=general_board.id
        )
        db_task = await task_service.get_task_by_id(task.id)

        assert task is db_task

    async def test_update_task(self, db, farm, general_board):
        """
        test that a task can be updated and the content is not the same.
        :param farm: Farm Fixture
        :return:
        """
        task_service = TaskService(db)
        task = await task_service.create_task(
            "new task", farm_id=farm.id, board_id=general_board.id
        )

        original_task = copy.deepcopy(await task_service.get_task_by_id(task.id))

        await task_service.update_task(task, content="updated task")

        updated_task = await task_service.get_task_by_id(task.id)

        assert original_task.content != updated_task.content

    async def test_delete_task(self, db, farm, general_board):
        """
        Test that a task can be deleted.
        :param farm: Farm Fixture.
        """
        task_service = TaskService(db)
        task = await task_service.create_task(
            "new task", farm_id=farm.id, board_id=general_board.id
        )
        await task_service.delete_task(task)

        deleted_task = await task_service.get_task_by_id(task.id)

        assert deleted_task is None

    async def test_move_task_to_a_different_column_renumbers_both_columns(
        self, db, farm, general_board, todo_column_id, done_column_id, tasks
    ):
        """
        Test that moving a task to a different column marks it 'completed'
        (via the target column's 'is_done') and renumbers positions in both
        the source and target columns.
        """
        task_service = TaskService(db)
        todo_tasks = [task for task in tasks if task.column_id == todo_column_id]
        moved_task, remaining_task = todo_tasks[0], todo_tasks[1]

        await task_service.move_task(moved_task, column_id=done_column_id, position=0)

        assert moved_task.column_id == done_column_id
        assert moved_task.position == 0
        assert moved_task.completed is True
        assert remaining_task.position == 0

    async def test_move_task_with_unknown_column_raises_not_found(self, db, farm, tasks):
        """
        Test that moving a task to a column that doesn't exist raises
        TaskReferenceNotFoundError.
        """
        task_service = TaskService(db)
        with pytest.raises(TaskReferenceNotFoundError):
            await task_service.move_task(tasks[0], column_id=uuid4(), position=0)

    async def test_move_task_to_a_column_on_a_different_board_raises_mismatch(
        self, db, farm, tasks, fieldwork_board
    ):
        """
        Test that moving a task to a column belonging to a different board
        raises TaskReferenceMismatchError.
        """
        task_service = TaskService(db)
        other_board_column_id = fieldwork_board.columns[0].id

        with pytest.raises(TaskReferenceMismatchError):
            await task_service.move_task(tasks[0], column_id=other_board_column_id, position=0)
