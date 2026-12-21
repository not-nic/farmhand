"""
API Route for Tasks.

This module contains routes for interacting with the Task API for managing notes
from a users Farm.

Routes:
    - GET /tasks: Get all tasks, with optional 'filter_by', 'farmland_id', 'season_id'
      and 'board_id' filters.
    - POST /tasks: Create a new task.
    - GET /tasks/{task_id}: Get a task by its ID.
    - DELETE /tasks/{task_id}: Delete a task.
    - PATCH /tasks/{task_id}: Update a task.
    - POST /tasks/{task_id}/move: Move a task to a column and position.

Dependencies:
    - CurrentFarm: Fetches the Field for the given field_id.
    - TaskDep: Task Dependency.
    - SessionDep: Database session object
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentFarm, SessionDep, TaskDep
from src.api.core.schema.tasks.tasks import (
    TaskMoveRequest,
    TaskRequest,
    TaskResponse,
    TasksResponse,
    TaskUpdate,
)
from src.api.exceptions.task_exceptions import (
    TaskReferenceMismatchError,
    TaskReferenceNotFoundError,
)
from src.api.services.tasks_service import TaskService

router = APIRouter(prefix="/farms/{id}/tasks", tags=["Tasks"])


@router.get("", status_code=status.HTTP_200_OK)
async def get_tasks(
    db: SessionDep,
    current_farm: CurrentFarm,
    filter_by: str | None = "",
    farmland_id: UUID | None = None,
    season_id: UUID | None = None,
    board_id: UUID | None = None,
) -> TasksResponse:
    """
    Return a list of all tasks associated with a farm.
    :param db: database session dependency
    :param current_farm: The current farm to get tasks for
    :param filter_by: filter by 'incomplete' and 'complete' tasks.
    :param farmland_id: filter to only tasks linked to this farmland.
    :param season_id: filter to only tasks linked to this season.
    :param board_id: filter to only tasks linked to this board.
    :return: (TasksResponse) pydantic model.
    """

    task_service = TaskService(db)
    tasks = await task_service.get_tasks(
        farm=current_farm,
        filter_by=filter_by,
        farmland_id=farmland_id,
        season_id=season_id,
        board_id=board_id,
    )

    task_responses = [TaskResponse.model_validate(task) for task in tasks]
    return TasksResponse(tasks=task_responses, count=len(task_responses))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(db: SessionDep, current_farm: CurrentFarm, task: TaskRequest) -> TaskResponse:
    """
    Create a task in the database.
    :param db: database session dependency
    :param current_farm: the current farm to create a task on.
    :param task: the TaskRequest object containing the board, column and content.
    :return: a new task.
    :raises: HTTPException 404 if farmland_id/season_id/board_id/column_id don't exist,
    422 if they belong to a different farm/board, 400 for other validation errors.
    """
    task_service = TaskService(db)
    try:
        new_task = await task_service.create_task(**task.model_dump(), farm_id=current_farm.id)
        return TaskResponse.model_validate(new_task)
    except TaskReferenceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskReferenceMismatchError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{task_id}", status_code=status.HTTP_200_OK)
async def get_task_by_id(task: TaskDep) -> TaskResponse:
    """
    Get a singular task by its ID.
    :param task: (Task) The task Dependency.
    :return: a TaskResponse object with task details
    :raises: HTTPException if task is not found, or does not belong to the user.
    """
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_task(db: SessionDep, task: TaskDep, task_update: TaskUpdate) -> None:
    """
    Update a task.
    :param db: Database session dependency
    :param task: (Task) The task Dependency.
    :param task_update: Task update request model.
    :return: 204 No content message.
    :raises: HTTPException 404 if farmland_id/season_id don't exist, 422 if they
    belong to a different farm, 400 for other validation errors.
    """
    task_service = TaskService(db)

    try:
        await task_service.update_task(task, **task_update.model_dump(exclude_none=True))
    except TaskReferenceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskReferenceMismatchError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(db: SessionDep, task: TaskDep) -> None:
    """
    Delete a task if the task exists.
    :param db: Database session dependency
    :param task: (Task) The task Dependency.
    :return: 204 No content message.
    """
    task_service = TaskService(db)
    await task_service.delete_task(task)


@router.post("/{task_id}/move", status_code=status.HTTP_204_NO_CONTENT)
async def move_task(
    task_id: Annotated[UUID, Path(title="The id of the task to move")],
    db: SessionDep,
    task: TaskDep,
    move: TaskMoveRequest,
) -> None:
    """
    Move a task to a column and position, renumbering positions in the source
    and target columns.
    :param task_id: the id of the task to move
    :param db: Database session dependency
    :param task: (Task) The task Dependency.
    :param move: the move request model.
    :return: 204 No content message.
    :raises: HTTPException 404 if the column doesn't exist, 422 if it belongs
    to a different board.
    """
    task_service = TaskService(db)

    try:
        await task_service.move_task(task, column_id=move.column_id, position=move.position)
    except TaskReferenceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskReferenceMismatchError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
