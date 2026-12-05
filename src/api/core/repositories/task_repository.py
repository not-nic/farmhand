"""
Task Repository containing database interactions with the Task Model.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import and_
from sqlalchemy.orm import Session

from src.api.core.db.models import Task
from src.api.core.repositories.base_repository import Repository


class TaskRepository(Repository[Task]):
    """
    Class containing the task repository for interacting with the Task Model.
    """

    def __init__(self, db: Session):
        super().__init__(db, Task)

    def get_completed_tasks(self, farm_id: UUID) -> list[type[Task]]:
        """
        Get all completed tasks relating to a farm.
        :return: list of tasks.
        """
        return (
            self.db.query(Task)
            .filter(Task.completed.is_(True), and_(Task.farm_id == farm_id))
            .all()
        )

    def get_incompleted_tasks(self, farm_id: UUID) -> list[type[Task]]:
        """
        Get all incomplete tasks relating to a farm.
        :return: list of tasks.
        """
        return (
            self.db.query(Task)
            .filter(Task.completed.is_(False), and_(Task.farm_id == farm_id))
            .all()
        )

    def filter_tasks(
        self,
        tasks: list[Task],
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> list[Task]:
        """
        Filter an already-fetched list of tasks by farmland_id and/or season_id.
        :param tasks: the tasks to filter.
        :param farmland_id: only tasks linked to this farmland.
        :param season_id: only tasks linked to this season.
        :return: the filtered list of tasks.
        """
        if farmland_id is not None:
            tasks = [task for task in tasks if task.farmland_id == farmland_id]

        if season_id is not None:
            tasks = [task for task in tasks if task.season_id == season_id]

        return tasks
