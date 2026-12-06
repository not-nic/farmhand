"""
TaskBoard Service Module for managing a farm's task boards and their columns.
"""

from uuid import UUID

from sqlalchemy.orm import Session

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

    def __init__(self, db: Session):
        self.db = db
        self.board_repository = TaskBoardRepository(db)
        self.column_repository = TaskColumnRepository(db)
        self.task_repository = TaskRepository(db)

    def get_boards(self, farm_id: UUID) -> list[TaskBoard]:
        """
        Get every board for a farm, with its columns, ordered by position.
        :param farm_id: the id of the farm.
        :return: a list of boards.
        """
        return self.board_repository.get_all_for_farm(farm_id)

    def get_board_by_id(self, board_id: UUID) -> TaskBoard | None:
        """
        Get a board by its ID.
        :param board_id: the id of the board.
        :return: (TaskBoard) the board if it exists.
        """
        return self.board_repository.get_by_id(board_id)

    def get_column_by_id(self, column_id: UUID) -> TaskColumn | None:
        """
        Get a column by its ID.
        :param column_id: the id of the column.
        :return: (TaskColumn) the column if it exists.
        """
        return self.column_repository.get_by_id(column_id)

    def create_board(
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
        position = self.board_repository.get_max_position(farm_id) + 1
        board = TaskBoard(farm_id=farm_id, name=name, kind=kind, position=position)
        self.db.add(board)
        self.db.flush()

        for col_position, column in enumerate(columns):
            self.db.add(
                TaskColumn(
                    board_id=board.id,
                    name=column.name,
                    position=col_position,
                    is_done=column.is_done,
                )
            )

        self.db.commit()
        self.db.refresh(board)
        return board

    def update_board(self, board: TaskBoard, name: str | None = None) -> None:
        """
        Update a board's name.
        :param board: the board to update.
        :param name: the new name.
        """
        if name is not None:
            self.board_repository.update(board, name=name)

    def delete_board(self, board: TaskBoard) -> None:
        """
        Delete a board.
        :param board: the board to delete.
        """
        self.board_repository.delete(board)

    def create_column(self, board: TaskBoard, name: str, is_done: bool = False) -> TaskColumn:
        """
        Create a new column on a board, appended after its existing columns.
        :param board: the board the column belongs to.
        :param name: the name of the column.
        :param is_done: whether tasks in this column are considered complete.
        :return: the newly created column.
        """
        position = self.column_repository.get_max_position(board.id) + 1
        return self.column_repository.create(
            board_id=board.id, name=name, position=position, is_done=is_done
        )

    def update_column(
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
            self.column_repository.update(column, **update_data)

    def delete_column(self, column: TaskColumn, move_to: UUID | None = None) -> None:
        """
        Delete a column, moving its tasks to another column on the same board
        first if it has any.
        :param column: the column to delete.
        :param move_to: the id of the column to move existing tasks to.
        :raises: LookupError if 'move_to' doesn't exist or belongs to a different board.
        :raises: ValueError if the column has tasks and no 'move_to' is given.
        """
        tasks = self.task_repository.get_all_for_column(column.id)

        if tasks:
            if move_to is None:
                raise ValueError("Column has tasks, specify 'move_to' to move them first.")

            target = self.column_repository.get_by_id(move_to)
            if not target or target.board_id != column.board_id:
                raise LookupError(f"Column '{move_to}' not found on this board.")

            next_position = self.task_repository.get_max_position(target.id) + 1
            for offset, task in enumerate(tasks):
                self.task_repository.update(
                    task, column_id=target.id, position=next_position + offset
                )

        self.column_repository.delete(column)

    def reorder_columns(self, board: TaskBoard, column_ids: list[UUID]) -> None:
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
            self.column_repository.update(columns_by_id[column_id], position=position)

    def get_board_detail(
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
        tasks = self.task_repository.filter_tasks(
            list(board.tasks), farmland_id=farmland_id, season_id=season_id
        )
        tasks = sorted(tasks, key=lambda task: (task.column.position, task.position))

        return TaskBoardDetailResponse(
            **TaskBoardResponse.model_validate(board).model_dump(),
            tasks=[TaskResponse.model_validate(task) for task in tasks],
        )
