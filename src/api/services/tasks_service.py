"""
Python module containing the TaskService used for creating and managing tasks in the
farmhand service.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from src.api.core.db.models import Farm, Task
from src.api.core.logger import logger
from src.api.core.repositories import FarmlandRepository, SeasonRepository, TaskRepository
from src.api.exceptions.task_exceptions import (
    TaskReferenceMismatchError,
    TaskReferenceNotFoundError,
)


class TaskService:
    """
    Task Service Class for creating, retrieving and managing users tasks.
    """

    def __init__(self, db: Session):
        self.MAX_TASK_LENGTH = 280
        self.db = db
        self.task_repository = TaskRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.season_repository = SeasonRepository(db)

    def get_tasks(
        self,
        farm: Farm,
        filter_by: str | None = "",
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> list[type[Task]] | list[Task]:
        """
        Get all task associated to a farm, filtered by either complete or not, and
        optionally by farmland_id and/or season_id.
        :param farm: (Farm) the farm to get tasks from.
        :param filter_by: (str) filter by complete or incomplete tasks.
        :param farmland_id: only tasks linked to this farmland.
        :param season_id: only tasks linked to this season.
        :return: List of Tasks.
        """
        logger.info(
            f"[Task Service]: Retrieving tasks for farm: '{farm.id}' - filtered by: {filter_by}"
        )

        if filter_by.lower() == "complete":
            tasks = self.task_repository.get_completed_tasks(farm_id=farm.id)
        elif filter_by.lower() == "incomplete":
            tasks = self.task_repository.get_incompleted_tasks(farm_id=farm.id)
        else:
            tasks = farm.tasks

        return self.task_repository.filter_tasks(
            tasks, farmland_id=farmland_id, season_id=season_id
        )

    def create_task(
        self,
        content: str,
        completed: bool,
        farm_id: UUID,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> Task:
        """
        Create a new task tied to a farm, and optionally to one of its farmlands
        and/or seasons.
        :param content: (str) the content of the task.
        :param completed: (bool) if the task is completed.
        :param farm_id: (UUID) the ID of the farm of the farm that the note belong too.
        :param farmland_id: an optional farmland to link the task to.
        :param season_id: an optional season to link the task to.
        :return: (Task) Task database object.
        """
        logger.info(f"[Task Service]: Creating new task for farm: '{farm_id}'...")

        self._check_task_length(content)
        self._validate_references(farm_id, farmland_id=farmland_id, season_id=season_id)

        return self.task_repository.create(
            content=content,
            completed=completed,
            farm_id=farm_id,
            farmland_id=farmland_id,
            season_id=season_id,
        )

    def get_task_by_id(self, task_id: UUID) -> Task | None:
        """
        Get a Task by its UUID.
        :param task_id: (uuid) the ID of the task.
        :return: (Task) if it exists.
        """
        logger.info(f"[Task Service]: Getting Task: '{task_id}'")
        return self.task_repository.get_by_id(task_id)

    def delete_task(self, task: Task) -> None:
        """
        Delete a task by its UUID.
        :param task: (uuid) the Task object.
        """
        logger.info(f"[Task Service]: Deleting Task: '{task.id}'")
        self.task_repository.delete(task)

    def update_task(
        self,
        task: Task,
        content: str | None = None,
        completed: bool | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> None:
        """
        Update a task by its content, completed status, farmland_id or season_id.
        :param task: the ID of the task to update.
        :param content: the new content to update an existing task
        :param completed: the new status of the task.
        :param farmland_id: an optional new farmland to link the task to.
        :param season_id: an optional new season to link the task to.
        :return: (Task) the updated task.
        """
        update_fields = {}

        if content is not None:
            self._check_task_length(content)
            update_fields["content"] = content
        if completed is not None:
            update_fields["completed"] = completed
        if farmland_id is not None:
            self._validate_references(task.farm_id, farmland_id=farmland_id)
            update_fields["farmland_id"] = farmland_id
        if season_id is not None:
            self._validate_references(task.farm_id, season_id=season_id)
            update_fields["season_id"] = season_id

        if update_fields:
            logger.info(f"[Task Service]: Updating Task: '{task.id}' with new content or status.")
            self.task_repository.update(obj=task, **update_fields)

    def _validate_references(
        self,
        farm_id: UUID,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> None:
        """
        Validate that an optional farmland_id and/or season_id exist and belong
        to the given farm.
        :param farm_id: the id of the farm the task belongs (or will belong) to.
        :param farmland_id: an optional farmland id to validate.
        :param season_id: an optional season id to validate.
        :raises: TaskReferenceNotFoundError if the farmland/season doesn't exist.
        :raises: TaskReferenceMismatchError if it exists but belongs to a different farm.
        """
        if farmland_id is not None:
            farmland = self.farmland_repository.get_by_id(farmland_id)
            if not farmland:
                raise TaskReferenceNotFoundError(f"Farmland '{farmland_id}' not found.")
            if farmland.farm_id != farm_id:
                raise TaskReferenceMismatchError(
                    f"Farmland '{farmland_id}' does not belong to this farm."
                )

        if season_id is not None:
            season = self.season_repository.get_by_id(season_id)
            if not season:
                raise TaskReferenceNotFoundError(f"Season '{season_id}' not found.")
            if season.farm_id != farm_id:
                raise TaskReferenceMismatchError(
                    f"Season '{season_id}' does not belong to this farm."
                )

    def _check_task_length(self, content: str) -> bool:
        """
        check the length of the task content
        :param content: the content to check.
        :return: (bool) if the task length is under the max task length.
        :raises: ValueError if task is too long.
        """
        if len(content) > self.MAX_TASK_LENGTH:
            raise ValueError(f"Tasks must be shorter than '{self.MAX_TASK_LENGTH}' characters.")
        return True
