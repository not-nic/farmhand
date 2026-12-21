"""
Task Repository containing database interactions with the Task Model.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from src.api.core.db.models import Task, TaskColumn
from src.api.core.repositories.base_repository import Repository


class TaskRepository(Repository[Task]):
    """
    Class containing the task repository for interacting with the Task Model.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, Task)

    async def get_all_for_column(self, column_id: UUID) -> list[Task]:
        """
        Get all tasks in a column, ordered by position.
        :param column_id: the id of the column.
        :return: a list of tasks.
        """
        stmt = select(Task).where(Task.column_id == column_id).order_by(Task.position)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_all_for_farmland(self, farmland_id: UUID) -> list[Task]:
        """
        Get all tasks linked to a farmland.
        :param farmland_id: the id of the farmland.
        :return: a list of tasks.
        """
        stmt = select(Task).where(Task.farmland_id == farmland_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_max_position(self, column_id: UUID) -> int:
        """
        Get the highest task position in a column.
        :param column_id: the id of the column.
        :return: the highest position, or -1 if the column has no tasks.
        """
        tasks = await self.get_all_for_column(column_id)
        return max((task.position for task in tasks), default=-1)

    async def get_tasks(
        self,
        farm_id: UUID | None = None,
        board_id: UUID | None = None,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
        completed: bool | None = None,
    ) -> list[Task]:
        """
        Get tasks matching every given filter, ordered by their column's
        position then their own position. Eager-loads each task's column.
        :param farm_id: (UUID | None) only tasks belonging to this farm.
        :param board_id: (UUID | None) only tasks belonging to this board.
        :param farmland_id: (UUID | None) only tasks linked to this farmland.
        :param season_id: (UUID | None) only tasks linked to this season.
        :param completed: (bool | None) only tasks whose column is (or isn't) done.
        :return: (list[Task]) the matching tasks.
        """
        stmt = (
            select(Task)
            .join(Task.column)
            .options(contains_eager(Task.column))
            .order_by(TaskColumn.position, Task.position)
        )

        if farm_id is not None:
            stmt = stmt.where(Task.farm_id == farm_id)
        if board_id is not None:
            stmt = stmt.where(Task.board_id == board_id)
        if farmland_id is not None:
            stmt = stmt.where(Task.farmland_id == farmland_id)
        if season_id is not None:
            stmt = stmt.where(Task.season_id == season_id)
        if completed is not None:
            stmt = stmt.where(TaskColumn.is_done == completed)

        return list((await self.db.execute(stmt)).scalars().all())

    async def move_to_farmland(self, from_farmland_ids: list[UUID], to_farmland_id: UUID) -> None:
        """
        Move every task on the given farmlands onto another farmland, without committing.
        :param from_farmland_ids: (list[UUID]) the farmlands to move tasks off of.
        :param to_farmland_id: (UUID) the farmland to move the tasks onto.
        """
        await self.db.execute(
            update(Task)
            .where(Task.farmland_id.in_(from_farmland_ids))
            .values(farmland_id=to_farmland_id)
        )
