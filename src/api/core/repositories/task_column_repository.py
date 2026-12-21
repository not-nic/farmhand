"""
TaskColumn Repository containing task column database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models.tasks import TaskColumn
from src.api.core.repositories.base_repository import Repository


class TaskColumnRepository(Repository[TaskColumn]):
    """
    TaskColumn Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, TaskColumn)

    async def get_all_for_board(self, board_id: UUID) -> list[TaskColumn]:
        """
        Get all columns for a board, ordered by position.
        :param board_id: the id of the board.
        :return: a list of columns.
        """
        stmt = (
            select(TaskColumn).where(TaskColumn.board_id == board_id).order_by(TaskColumn.position)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_max_position(self, board_id: UUID) -> int:
        """
        Get the highest column position for a board.
        :param board_id: the id of the board.
        :return: the highest position, or -1 if the board has no columns.
        """
        columns = await self.get_all_for_board(board_id)
        return max((column.position for column in columns), default=-1)
