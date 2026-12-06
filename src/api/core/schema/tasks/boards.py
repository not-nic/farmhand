"""
Python module containing pydantic models for TaskBoards and TaskColumns.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.api.constants import TaskBoardKind
from src.api.core.schema.tasks.tasks import TaskResponse

Name = Annotated[str, StringConstraints(min_length=1, max_length=50, strip_whitespace=True)]


class TaskColumnRequest(BaseModel):
    """
    Request model for creating a new column on a board.
    """

    name: Name
    is_done: bool = False


class TaskColumnUpdate(BaseModel):
    """
    Request model for updating a column's name and/or 'is_done' flag.
    """

    name: str | None = None
    is_done: bool | None = None


class TaskColumnOrderRequest(BaseModel):
    """
    Request model for reordering a board's columns.
    """

    column_ids: list[UUID]


class TaskColumnResponse(BaseModel):
    """
    Response model for a singular column.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    board_id: UUID
    name: str
    position: int
    is_done: bool


class TaskBoardRequest(BaseModel):
    """
    Request model for creating a new board, with its columns.
    """

    name: Name
    kind: TaskBoardKind = TaskBoardKind.GENERAL
    columns: Annotated[list[TaskColumnRequest], Field(min_length=1, max_length=20)]


class TaskBoardUpdate(BaseModel):
    """
    Request model for updating a board's name.
    """

    name: str | None = None


class TaskBoardResponse(BaseModel):
    """
    Response model for a singular board and its columns.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    name: str
    kind: TaskBoardKind
    position: int
    created_at: datetime
    columns: list[TaskColumnResponse]


class TaskBoardsResponse(BaseModel):
    """
    Response model for a list of boards.
    """

    boards: list[TaskBoardResponse]
    count: int


class TaskBoardDetailResponse(TaskBoardResponse):
    """
    Response model for a board, its columns and its tasks.
    """

    tasks: list[TaskResponse]
