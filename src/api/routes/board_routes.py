"""
API Routes for a farm's task boards and their columns.

Routes:
    - GET /farms/{id}/boards: Get all boards for a farm, with their columns.
    - POST /farms/{id}/boards: Create a new board with its columns.
    - GET /farms/{id}/boards/{board_id}: Get a board, its columns and tasks.
    - PATCH /farms/{id}/boards/{board_id}: Rename a board.
    - DELETE /farms/{id}/boards/{board_id}: Delete a board.
    - POST /farms/{id}/boards/{board_id}/columns: Create a new column.
    - PATCH /farms/{id}/boards/{board_id}/columns/{column_id}: Rename/update a column.
    - DELETE /farms/{id}/boards/{board_id}/columns/{column_id}: Delete a column.
    - PUT /farms/{id}/boards/{board_id}/columns/order: Reorder a board's columns.

Dependencies:
    - CurrentFarm: Fetches the Farm for the given farm_id.
    - CurrentBoard: Fetches the TaskBoard for the given board_id.
    - CurrentColumn: Fetches the TaskColumn for the given column_id.
    - SessionDep: Database session object
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentBoard, CurrentColumn, CurrentFarm, SessionDep
from src.api.core.schema.tasks.boards import (
    TaskBoardDetailResponse,
    TaskBoardRequest,
    TaskBoardResponse,
    TaskBoardsResponse,
    TaskBoardUpdate,
    TaskColumnOrderRequest,
    TaskColumnRequest,
    TaskColumnResponse,
    TaskColumnUpdate,
)
from src.api.services.task_board_service import TaskBoardService

router = APIRouter(prefix="/farms/{id}/boards", tags=["Task Boards"])


@router.get("", status_code=status.HTTP_200_OK)
async def get_boards(db: SessionDep, current_farm: CurrentFarm) -> TaskBoardsResponse:
    """
    Get all boards for a farm, with their columns, ordered by position.
    :param db: database session dependency
    :param current_farm: the farm to get boards for
    :return: (TaskBoardsResponse) the farm's boards and their count.
    """
    boards = await TaskBoardService(db).get_boards(current_farm.id)
    board_responses = [TaskBoardResponse.model_validate(board) for board in boards]
    return TaskBoardsResponse(boards=board_responses, count=len(board_responses))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_board(
    db: SessionDep, current_farm: CurrentFarm, board: TaskBoardRequest
) -> TaskBoardResponse:
    """
    Create a new board and its columns for a farm, in a single transaction.
    :param db: database session dependency
    :param current_farm: the farm to create the board on
    :param board: the board request model, including its columns
    :return: (TaskBoardResponse) the newly created board, with its columns.
    """
    new_board = await TaskBoardService(db).create_board(
        farm_id=current_farm.id, name=board.name, kind=board.kind, columns=board.columns
    )
    return TaskBoardResponse.model_validate(new_board)


@router.get("/{board_id}", status_code=status.HTTP_200_OK)
async def get_board(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    db: SessionDep,
    board: CurrentBoard,
    farmland_id: UUID | None = None,
    season_id: UUID | None = None,
) -> TaskBoardDetailResponse:
    """
    Get a board with its columns and tasks, ordered by position.
    :param board_id: the id of the board
    :param db: database session dependency
    :param board: the board dependency
    :param farmland_id: filter to only tasks linked to this farmland.
    :param season_id: filter to only tasks linked to this season.
    :return: (TaskBoardDetailResponse) the board, its columns and tasks.
    """
    return await TaskBoardService(db).get_board_detail(
        board, farmland_id=farmland_id, season_id=season_id
    )


@router.patch("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_board(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    db: SessionDep,
    board: CurrentBoard,
    board_update: TaskBoardUpdate,
) -> None:
    """
    Rename a board.
    :param board_id: the id of the board
    :param db: database session dependency
    :param board: the board dependency
    :param board_update: the board update request model
    """
    await TaskBoardService(db).update_board(board, name=board_update.name)


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_board(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    db: SessionDep,
    board: CurrentBoard,
) -> None:
    """
    Delete a board.
    :param board_id: the id of the board
    :param db: database session dependency
    :param board: the board dependency
    """
    await TaskBoardService(db).delete_board(board)


@router.post("/{board_id}/columns", status_code=status.HTTP_201_CREATED)
async def create_column(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    db: SessionDep,
    board: CurrentBoard,
    column: TaskColumnRequest,
) -> TaskColumnResponse:
    """
    Create a new column on a board.
    :param board_id: the id of the board
    :param db: database session dependency
    :param board: the board dependency
    :param column: the column request model
    :return: (TaskColumnResponse) the newly created column.
    """
    new_column = await TaskBoardService(db).create_column(
        board, name=column.name, is_done=column.is_done
    )
    return TaskColumnResponse.model_validate(new_column)


@router.put("/{board_id}/columns/order", status_code=status.HTTP_204_NO_CONTENT)
async def reorder_columns(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    db: SessionDep,
    board: CurrentBoard,
    order: TaskColumnOrderRequest,
) -> None:
    """
    Reorder a board's columns to match the given order.
    :param board_id: the id of the board
    :param db: database session dependency
    :param board: the board dependency
    :param order: the new column order request model
    :raises: HTTPException 422 if the ids given don't exactly match the board's columns.
    """
    try:
        await TaskBoardService(db).reorder_columns(board, order.column_ids)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.patch("/{board_id}/columns/{column_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_column(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    column_id: Annotated[UUID, Path(title="The id of the column")],
    db: SessionDep,
    column: CurrentColumn,
    column_update: TaskColumnUpdate,
) -> None:
    """
    Rename a column and/or update its 'is_done' flag.
    :param board_id: the id of the board
    :param column_id: the id of the column
    :param db: database session dependency
    :param column: the column dependency
    :param column_update: the column update request model
    """
    await TaskBoardService(db).update_column(
        column, name=column_update.name, is_done=column_update.is_done
    )


@router.delete("/{board_id}/columns/{column_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_column(
    board_id: Annotated[UUID, Path(title="The id of the board")],
    column_id: Annotated[UUID, Path(title="The id of the column")],
    db: SessionDep,
    column: CurrentColumn,
    move_to: UUID | None = None,
) -> None:
    """
    Delete a column, moving its tasks to another column first if it has any.
    :param board_id: the id of the board
    :param column_id: the id of the column
    :param db: database session dependency
    :param column: the column dependency
    :param move_to: the id of the column to move existing tasks to.
    :raises: HTTPException 404 if 'move_to' doesn't exist on this board, 409 if
    the column has tasks and no 'move_to' is given.
    """
    try:
        await TaskBoardService(db).delete_column(column, move_to=move_to)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
