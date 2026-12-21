"""
TaskBoard Service Module for managing a farm's task boards and their columns.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import TaskBoardKind
from src.api.core.db.models.tasks import TaskBoard, TaskColumn
from src.api.core.repositories import TaskBoardRepository, TaskColumnRepository, TaskRepository
from src.api.core.schema.tasks.boards import (
    TaskBoardDetailResponse,
    TaskBoardResponse,
    TaskColumnRequest,
)
from src.api.core.schema.tasks.tasks import TaskResponse


class TaskBoardService:
    """
    TaskBoard Service class for creating and managing a farm's task boards
    and the columns on each board.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.board_repository = TaskBoardRepository(db)
        self.column_repository = TaskColumnRepository(db)
        self.task_repository = TaskRepository(db)

    async def get_boards(self, farm_id: UUID) -> list[TaskBoard]:
        """
        Get every board for a farm, with its columns, ordered by position.
        :param farm_id: the id of the farm.
        :return: a list of boards.
        """
        return await self.board_repository.get_all_for_farm(farm_id)

    async def get_board_by_id(self, board_id: UUID) -> TaskBoard | None:
        """
        Get a board by its ID.
        :param board_id: the id of the board.
        :return: (TaskBoard) the board if it exists.
        """
        return await self.board_repository.get_by_id(board_id)

    async def get_column_by_id(self, column_id: UUID) -> TaskColumn | None:
        """
        Get a column by its ID.
        :param column_id: the id of the column.
        :return: (TaskColumn) the column if it exists.
        """
        return await self.column_repository.get_by_id(column_id)

    async def create_board(
        self, farm_id: UUID, name: str, kind: TaskBoardKind, columns: list[TaskColumnRequest]
    ) -> TaskBoard:
        """
        Create a new board and its columns for a farm, in a single transaction,
        appended after the farm's existing boards.
        :param farm_id: the id of the farm the board belongs to.
        :param name: the name of the board.
        :param kind: the kind of board.
        :param columns: the board's columns, in order.
        :return: the newly created board, with its columns.
        """
        position = await self.board_repository.get_max_position(farm_id) + 1
        board = TaskBoard(farm_id=farm_id, name=name, kind=kind, position=position)
        self.db.add(board)
        await self.db.flush()

        for col_position, column in enumerate(columns):
            self.db.add(
                TaskColumn(
                    board_id=board.id,
                    name=column.name,
                    position=col_position,
                    is_done=column.is_done,
                )
            )

        await self.db.commit()
        await self.db.refresh(board)
        return board

    async def update_board(self, board: TaskBoard, name: str | None = None) -> None:
        """
        Update a board's name.
        :param board: the board to update.
        :param name: the new name.
        """
        if name is not None:
            await self.board_repository.update(board, name=name)

    async def delete_board(self, board: TaskBoard) -> None:
        """
        Delete a board.
        :param board: the board to delete.
        """
        await self.board_repository.delete(board)

    async def create_column(self, board: TaskBoard, name: str, is_done: bool = False) -> TaskColumn:
        """
        Create a new column on a board, appended after its existing columns.
        :param board: the board the column belongs to.
        :param name: the name of the column.
        :param is_done: whether tasks in this column are considered complete.
        :return: the newly created column.
        """
        position = await self.column_repository.get_max_position(board.id) + 1
        return await self.column_repository.create(
            board_id=board.id, name=name, position=position, is_done=is_done
        )

    async def update_column(
        self, column: TaskColumn, name: str | None = None, is_done: bool | None = None
    ) -> None:
        """
        Update a column's name and/or 'is_done' flag.
        :param column: the column to update.
        :param name: the new name.
        :param is_done: the new 'is_done' flag.
        """
        update_data = {}

        if name is not None:
            update_data["name"] = name
        if is_done is not None:
            update_data["is_done"] = is_done

        if update_data:
            await self.column_repository.update(column, **update_data)

    async def delete_column(self, column: TaskColumn, move_to: UUID | None = None) -> None:
        """
        Delete a column, moving its tasks to another column on the same board
        first if it has any.
        :param column: the column to delete.
        :param move_to: the id of the column to move existing tasks to.
        :raises: LookupError if 'move_to' doesn't exist or belongs to a different board.
        :raises: ValueError if the column has tasks and no 'move_to' is given.
        """
        tasks = await self.task_repository.get_all_for_column(column.id)

        if tasks:
            if move_to is None:
                raise ValueError("Column has tasks, specify 'move_to' to move them first.")

            target = await self.column_repository.get_by_id(move_to)
            if not target or target.board_id != column.board_id:
                raise LookupError(f"Column '{move_to}' not found on this board.")

            next_position = await self.task_repository.get_max_position(target.id) + 1
            for offset, task in enumerate(tasks):
                await self.task_repository.update(
                    task, column_id=target.id, position=next_position + offset
                )

        await self.column_repository.delete(column)

    async def reorder_columns(self, board: TaskBoard, column_ids: list[UUID]) -> None:
        """
        Reorder a board's columns to match the given order.
        :param board: the board whose columns are being reordered.
        :param column_ids: every column id on the board, in the new order.
        :raises: ValueError if the ids given don't exactly match the board's columns.
        """
        existing_ids = {column.id for column in board.columns}

        if set(column_ids) != existing_ids or len(column_ids) != len(existing_ids):
            raise ValueError("'column_ids' must contain every column on this board, exactly once.")

        columns_by_id = {column.id: column for column in board.columns}
        for position, column_id in enumerate(column_ids):
            await self.column_repository.update(columns_by_id[column_id], position=position)

    async def get_board_detail(
        self,
        board: TaskBoard,
        farmland_id: UUID | None = None,
        season_id: UUID | None = None,
    ) -> TaskBoardDetailResponse:
        """
        Get a board with its columns and tasks, ordered by position, optionally
        filtered by farmland_id and/or season_id.
        :param board: the board to get details for.
        :param farmland_id: only tasks linked to this farmland.
        :param season_id: only tasks linked to this season.
        :return: the board detail response model.
        """
        tasks = await self.task_repository.get_tasks(
            board_id=board.id, farmland_id=farmland_id, season_id=season_id
        )

        return TaskBoardDetailResponse(
            **TaskBoardResponse.model_validate(board).model_dump(),
            tasks=[TaskResponse.model_validate(task) for task in tasks],
        )
