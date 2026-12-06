"""
Task Repository containing database interactions with the Task Model.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.core.db.models import Task
from src.api.core.repositories.base_repository import Repository


class TaskRepository(Repository[Task]):
    """
    Class containing the task repository for interacting with the Task Model.
    """

    def __init__(self, db: Session):
        super().__init__(db, Task)

    def get_all_for_column(self, column_id: UUID) -> list[Task]:
        """
        Get all tasks in a column, ordered by position.
        :param column_id: the id of the column.
        :return: a list of tasks.
        """
        stmt = select(Task).where(Task.column_id == column_id).order_by(Task.position)
        return list(self.db.execute(stmt).scalars().all())

    def get_all_for_farmland(self, farmland_id: UUID) -> list[Task]:
        """
        Get all tasks linked to a farmland.
        :param farmland_id: the id of the farmland.
        :return: a list of tasks.
        """
        stmt = select(Task).where(Task.farmland_id == farmland_id)
        return list(self.db.execute(stmt).scalars().all())

    def get_max_position(self, column_id: UUID) -> int:
        """
        Get the highest task position in a column.
        :param column_id: the id of the column.
        :return: the highest position, or -1 if the column has no tasks.
        """
        tasks = self.get_all_for_column(column_id)
        return max((task.position for task in tasks), default=-1)

    def filter_tasks(
        self,
        tasks: list[Task],
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
        board_id: UUID | None = None,
    ) -> list[Task]:
        """
        Filter an already-fetched list of tasks by farmland_id, season_id and/or board_id.
        :param tasks: the tasks to filter.
        :param farmland_id: only tasks linked to this farmland.
        :param season_id: only tasks linked to this season.
        :param board_id: only tasks linked to this board.
        :return: the filtered list of tasks.
        """
        if farmland_id is not None:
            tasks = [task for task in tasks if task.farmland_id == farmland_id]

        if season_id is not None:
            tasks = [task for task in tasks if task.season_id == season_id]

        if board_id is not None:
            tasks = [task for task in tasks if task.board_id == board_id]

        return tasks
