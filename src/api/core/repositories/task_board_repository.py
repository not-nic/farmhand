"""
TaskBoard Repository containing task board database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models.tasks import TaskBoard
from src.api.core.repositories.base_repository import Repository


class TaskBoardRepository(Repository[TaskBoard]):
    """
    TaskBoard Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, TaskBoard)

    async def get_all_for_farm(self, farm_id: UUID) -> list[TaskBoard]:
        """
        Get all boards for a farm, ordered by position.
        :param farm_id: the id of the farm.
        :return: a list of boards.
        """
        stmt = select(TaskBoard).where(TaskBoard.farm_id == farm_id).order_by(TaskBoard.position)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_max_position(self, farm_id: UUID) -> int:
        """
        Get the highest board position for a farm.
        :param farm_id: the id of the farm.
        :return: the highest position, or -1 if the farm has no boards.
        """
        boards = await self.get_all_for_farm(farm_id)
        return max((board.position for board in boards), default=-1)
