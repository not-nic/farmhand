"""
Python module containing pydantic models for Tasks.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints


class TaskRequest(BaseModel):
    """
    Request model for creating a new task. column_id defaults to the board's
    first column when not given.
    """

    content: Annotated[str, StringConstraints(min_length=10, max_length=280, strip_whitespace=True)]
    board_id: UUID
    column_id: UUID | None = None
    farmland_id: UUID | None = None
    season_id: UUID | None = None


class TaskUpdate(BaseModel):
    """
    Request model for updating a task's content and/or references.
    """

    content: (
        Annotated[str, StringConstraints(min_length=10, max_length=280, strip_whitespace=True)]
        | None
    ) = None
    farmland_id: UUID | None = None
    season_id: UUID | None = None


class TaskMoveRequest(BaseModel):
    """
    Request model for moving a task to a column and position.
    """

    column_id: UUID
    position: int


class TaskResponse(BaseModel):
    """
    Response model for a singular task. 'completed' is derived from the
    task's column.
    """

    id: UUID
    content: str
    board_id: UUID
    column_id: UUID
    position: int
    completed: bool
    created_at: datetime
    farmland_id: UUID | None = None
    season_id: UUID | None = None

    class Config:
        from_attributes = True


class TasksResponse(BaseModel):
    """
    Response Model for a list of tasks.
    """

    tasks: list[TaskResponse]
    count: int
