"""
Task Repository unit tests.
"""

from uuid import UUID

import pytest

from src.api.core.repositories import TaskRepository


@pytest.mark.usefixtures("db", "unit_test_user")
class TestTaskRepository:
    @pytest.fixture
    def todo_column_id(self, general_board):
        """The 'To do' column id on the farm's General board."""
        return next(column for column in general_board.columns if not column.is_done).id

    @pytest.fixture
    def done_column_id(self, general_board):
        """The 'Done' column id on the farm's General board."""
        return next(column for column in general_board.columns if column.is_done).id

    async def test_get_tasks_filters_by_farm_id(
        self, db, farm, general_board, todo_column_id, tasks
    ):
        """
        Test that only tasks belonging to the given farm are returned.
        :param db: (Session) database session fixture.
        :param farm: (Farm) farm fixture.
        :param general_board: (TaskBoard) general board fixture.
        :param todo_column_id: (UUID) the 'To do' column's id.
        :param tasks: (list[Task]) tasks fixture.
        """
        task_repository = TaskRepository(db)
        other_farm_id = UUID("3ba72831-2faa-4fae-87b2-6a4cbab16b34")
        await task_repository.create(
            content="different farm task",
            farm_id=other_farm_id,
            board_id=general_board.id,
            column_id=todo_column_id,
            position=99,
        )

        result = await task_repository.get_tasks(farm_id=farm.id)

        assert len(result) == len(tasks)
        assert all(task.farm_id == farm.id for task in result)

    async def test_get_tasks_filters_by_board_id(self, db, tasks, general_board, fieldwork_board):
        """
        Test that only tasks belonging to the given board are returned.
        :param db: (Session) database session fixture.
        :param tasks: (list[Task]) tasks fixture.
        :param general_board: (TaskBoard) general board fixture.
        :param fieldwork_board: (TaskBoard) fieldwork board fixture.
        """
        task_repository = TaskRepository(db)

        result = await task_repository.get_tasks(board_id=general_board.id)

        assert len(result) == len(tasks)
        assert all(task.board_id == general_board.id for task in result)

    async def test_get_tasks_filters_by_farmland_id(self, db, tasks, base_game_farmland):
        """
        Test that only tasks linked to the given farmland are returned.
        :param db: (Session) database session fixture.
        :param tasks: (list[Task]) tasks fixture.
        :param base_game_farmland: (Farmland) base game farmland fixture.
        """
        task_repository = TaskRepository(db)
        await task_repository.update(tasks[0], farmland_id=base_game_farmland.id)

        result = await task_repository.get_tasks(farmland_id=base_game_farmland.id)

        assert [task.id for task in result] == [tasks[0].id]

    async def test_get_tasks_filters_by_season_id(self, db, tasks, active_season):
        """
        Test that only tasks linked to the given season are returned.
        :param db: (Session) database session fixture.
        :param tasks: (list[Task]) tasks fixture.
        :param active_season: (Season) active season fixture.
        """
        task_repository = TaskRepository(db)
        await task_repository.update(tasks[1], season_id=active_season.id)

        result = await task_repository.get_tasks(season_id=active_season.id)

        assert [task.id for task in result] == [tasks[1].id]

    async def test_get_tasks_filters_by_completed(self, db, farm, tasks, done_column_id):
        """
        Test that 'completed' filters tasks by their column's 'is_done' flag.
        :param db: (Session) database session fixture.
        :param farm: (Farm) farm fixture.
        :param tasks: (list[Task]) tasks fixture.
        :param done_column_id: (UUID) the 'Done' column's id.
        """
        task_repository = TaskRepository(db)

        completed = await task_repository.get_tasks(farm_id=farm.id, completed=True)
        incomplete = await task_repository.get_tasks(farm_id=farm.id, completed=False)

        assert [task.column_id for task in completed] == [done_column_id]
        assert all(task.column_id != done_column_id for task in incomplete)
        assert len(completed) + len(incomplete) == len(tasks)

    async def test_get_tasks_orders_by_column_position_then_task_position(
        self, db, general_board, todo_column_id, done_column_id, tasks
    ):
        """
        Test that tasks are ordered by their column's position, then by their
        own position within it.
        :param db: (Session) database session fixture.
        :param general_board: (TaskBoard) general board fixture.
        :param todo_column_id: (UUID) the 'To do' column's id.
        :param done_column_id: (UUID) the 'Done' column's id.
        :param tasks: (list[Task]) tasks fixture.
        """
        task_repository = TaskRepository(db)
        todo_tasks = [task for task in tasks if task.column_id == todo_column_id]
        done_tasks = [task for task in tasks if task.column_id == done_column_id]

        result = await task_repository.get_tasks(board_id=general_board.id)

        assert [task.id for task in result] == [
            todo_tasks[0].id,
            todo_tasks[1].id,
            done_tasks[0].id,
        ]
