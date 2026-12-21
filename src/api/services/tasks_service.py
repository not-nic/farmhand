"""
Python module containing the TaskService used for creating and managing tasks in the
farmhand service.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models import Farm, Task
from src.api.core.logger import logger
from src.api.core.repositories import (
    FarmlandRepository,
    SeasonRepository,
    TaskBoardRepository,
    TaskColumnRepository,
    TaskRepository,
)
from src.api.exceptions.task_exceptions import (
    TaskReferenceMismatchError,
    TaskReferenceNotFoundError,
)


class TaskService:
    """
    Task Service Class for creating, retrieving and managing users tasks.
    """

    def __init__(self, db: AsyncSession):
        self.MAX_TASK_LENGTH = 280
        self.db = db
        self.task_repository = TaskRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.season_repository = SeasonRepository(db)
        self.task_board_repository = TaskBoardRepository(db)
        self.task_column_repository = TaskColumnRepository(db)

    async def get_tasks(
        self,
        farm: Farm,
        filter_by: str | None = "",
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
        board_id: UUID | None = None,
    ) -> list[Task]:
        """
        Get all tasks associated to a farm, filtered by either complete or not, and
        optionally by farmland_id, season_id and/or board_id.
        :param farm: (Farm) the farm to get tasks from.
        :param filter_by: (str) filter by complete or incomplete tasks.
        :param farmland_id: only tasks linked to this farmland.
        :param season_id: only tasks linked to this season.
        :param board_id: only tasks linked to this board.
        :return: List of Tasks.
        """
        logger.info(
            "[Task Service]: Retrieving tasks for farm: '%s' - filtered by: %s",
            farm.id,
            filter_by,
        )

        completed = {"complete": True, "incomplete": False}.get(filter_by.lower())

        return await self.task_repository.get_tasks(
            farm_id=farm.id,
            board_id=board_id,
            farmland_id=farmland_id,
            season_id=season_id,
            completed=completed,
        )

    async def create_task(
        self,
        content: str,
        farm_id: UUID,
        board_id: UUID,
        column_id: UUID | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> Task:
        """
        Create a new task on a board, in a given column (or the board's first
        column if not given), and optionally linked to a farmland and/or season.
        :param content: (str) the content of the task.
        :param farm_id: (UUID) the ID of the farm that the task belongs too.
        :param board_id: (UUID) the board the task belongs to.
        :param column_id: an optional column to place the task in, defaults to
        the board's first column.
        :param farmland_id: an optional farmland to link the task to.
        :param season_id: an optional season to link the task to.
        :return: (Task) Task database object.
        :raises: TaskReferenceNotFoundError / TaskReferenceMismatchError if any
        reference doesn't exist or belongs to a different farm/board.
        """
        logger.info("[Task Service]: Creating new task for farm: '%s'...", farm_id)

        self._check_task_length(content)
        await self._validate_references(
            farm_id,
            farmland_id=farmland_id,
            season_id=season_id,
            board_id=board_id,
            column_id=column_id,
        )

        if column_id is None:
            columns = await self.task_column_repository.get_all_for_board(board_id)
            if not columns:
                raise ValueError(f"Board '{board_id}' has no columns.")
            column_id = columns[0].id

        position = await self.task_repository.get_max_position(column_id) + 1

        return await self.task_repository.create(
            content=content,
            farm_id=farm_id,
            board_id=board_id,
            column_id=column_id,
            position=position,
            farmland_id=farmland_id,
            season_id=season_id,
        )

    async def get_task_by_id(self, task_id: UUID) -> Task | None:
        """
        Get a Task by its UUID.
        :param task_id: (uuid) the ID of the task.
        :return: (Task) if it exists.
        """
        logger.info("[Task Service]: Getting Task: '%s'", task_id)
        return await self.task_repository.get_by_id(task_id)

    async def delete_task(self, task: Task) -> None:
        """
        Delete a task by its UUID.
        :param task: (uuid) the Task object.
        """
        logger.info("[Task Service]: Deleting Task: '%s'", task.id)
        await self.task_repository.delete(task)

    async def update_task(
        self,
        task: Task,
        content: str | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> None:
        """
        Update a task's content, farmland_id or season_id.
        :param task: the task to update.
        :param content: the new content to update an existing task
        :param farmland_id: an optional new farmland to link the task to.
        :param season_id: an optional new season to link the task to.
        """
        update_fields = {}

        if content is not None:
            self._check_task_length(content)
            update_fields["content"] = content
        if farmland_id is not None:
            await self._validate_references(task.farm_id, farmland_id=farmland_id)
            update_fields["farmland_id"] = farmland_id
        if season_id is not None:
            await self._validate_references(task.farm_id, season_id=season_id)
            update_fields["season_id"] = season_id

        if update_fields:
            logger.info("[Task Service]: Updating Task: '%s' with new content or status.", task.id)
            await self.task_repository.update(obj=task, **update_fields)

    async def move_task(self, task: Task, column_id: UUID, position: int) -> None:
        """
        Move a task to a column and position, renumbering positions in both
        the source and target columns.
        :param task: the task to move.
        :param column_id: the column to move the task to.
        :param position: the position to insert the task at within the column.
        :raises: TaskReferenceNotFoundError if the column doesn't exist.
        :raises: TaskReferenceMismatchError if the column doesn't belong to the
        task's board.
        """
        target_column = await self.task_column_repository.get_by_id(column_id)
        if not target_column:
            raise TaskReferenceNotFoundError(f"Column '{column_id}' not found.")
        if target_column.board_id != task.board_id:
            raise TaskReferenceMismatchError(
                f"Column '{column_id}' does not belong to this task's board."
            )

        if task.column_id != column_id:
            source_tasks = [
                other
                for other in await self.task_repository.get_all_for_column(task.column_id)
                if other.id != task.id
            ]
            for new_position, other_task in enumerate(source_tasks):
                await self.task_repository.update(other_task, position=new_position)

        target_tasks = [
            other
            for other in await self.task_repository.get_all_for_column(column_id)
            if other.id != task.id
        ]
        target_tasks.insert(max(0, min(position, len(target_tasks))), task)

        for new_position, ordered_task in enumerate(target_tasks):
            await self.task_repository.update(
                ordered_task, column_id=column_id, position=new_position
            )

    async def _validate_references(
        self,
        farm_id: UUID,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
        board_id: UUID | None = None,
        column_id: UUID | None = None,
    ) -> None:
        """
        Validate that an optional farmland_id, season_id, board_id and/or
        column_id exist and belong to the given farm (and board, for column_id).
        :param farm_id: the id of the farm the task belongs (or will belong) to.
        :param farmland_id: an optional farmland id to validate.
        :param season_id: an optional season id to validate.
        :param board_id: an optional board id to validate.
        :param column_id: an optional column id to validate.
        :raises: TaskReferenceNotFoundError if the reference doesn't exist.
        :raises: TaskReferenceMismatchError if it exists but belongs elsewhere.
        """
        if farmland_id is not None:
            farmland = await self.farmland_repository.get_by_id(farmland_id)
            if not farmland:
                raise TaskReferenceNotFoundError(f"Farmland '{farmland_id}' not found.")
            if farmland.farm_id != farm_id:
                raise TaskReferenceMismatchError(
                    f"Farmland '{farmland_id}' does not belong to this farm."
                )
            if farmland.combined_into_id is not None:
                raise TaskReferenceMismatchError(
                    f"Farmland '{farmland_id}' is part of a combined field."
                )

        if season_id is not None:
            season = await self.season_repository.get_by_id(season_id)
            if not season:
                raise TaskReferenceNotFoundError(f"Season '{season_id}' not found.")
            if season.farm_id != farm_id:
                raise TaskReferenceMismatchError(
                    f"Season '{season_id}' does not belong to this farm."
                )

        if board_id is not None:
            board = await self.task_board_repository.get_by_id(board_id)
            if not board:
                raise TaskReferenceNotFoundError(f"Board '{board_id}' not found.")
            if board.farm_id != farm_id:
                raise TaskReferenceMismatchError(
                    f"Board '{board_id}' does not belong to this farm."
                )

        if column_id is not None:
            column = await self.task_column_repository.get_by_id(column_id)
            if not column:
                raise TaskReferenceNotFoundError(f"Column '{column_id}' not found.")
            if board_id is not None and column.board_id != board_id:
                raise TaskReferenceMismatchError(
                    f"Column '{column_id}' does not belong to board '{board_id}'."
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
