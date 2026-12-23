"""
Module for FastAPI Dependencies that need to be called / injected before methods can be called.
"""

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.api.core.config import settings
from src.api.core.db import get_db
from src.api.core.db.models import Task
from src.api.core.db.models.crops import Crop
from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.db.models.seasons import Season
from src.api.core.db.models.tasks import TaskBoard, TaskColumn
from src.api.core.db.models.users import User
from src.api.core.logger import logger
from src.api.core.repositories import UserRepository
from src.api.core.security import Security
from src.api.services.crop_service import CropService
from src.api.services.farm_service import FarmService
from src.api.services.farmland_service import FarmlandService
from src.api.services.season_service import SeasonService
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService

SessionDep = Annotated[AsyncSession, Depends(get_db)]

bearer_scheme = HTTPBearer(auto_error=False)
BEARER_CHALLENGE = {"WWW-Authenticate": "Bearer"}


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: SessionDep,
) -> User:
    """
    Get the current user from the access token in the Authorization header.
    :param credentials: the bearer credentials of the request, if it has any
    :param db: database session
    :return: (User) the user associated with the request.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers=BEARER_CHALLENGE,
        )

    try:
        user_repository = UserRepository(db)
        token = Security.decode_jwt(credentials.credentials)
        user = await user_repository.get_by_id(token.sub)

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers=BEARER_CHALLENGE,
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers=BEARER_CHALLENGE,
        )

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers=BEARER_CHALLENGE,
        )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def is_service_user(current_user: CurrentUser) -> bool:
    """
    (Temp) dependency to check if the current logged-in user
    is the service user to trigger scrape commands.
    :param current_user: the current logged-in user
    :return: (Bool) if the current user is the service-user
    """

    if current_user.username != settings.SERVICE_USER_USERNAME or not current_user.has_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )
    return True


ServiceUser = Annotated[bool, Depends(is_service_user)]


async def get_farm(id: UUID, db: SessionDep, current_user: CurrentUser) -> Farm:
    """
    Dependency to get the farm for a given user.
    :param id: (UUID) The ID of the Farm to retrieve.
    :param db: Database session dependency.
    :param current_user: (User) A user object.
    :return: (Farm) The request farm.
    :raises: (HTTPException) 404 If the farm is not found, or a 403 if the
    user does not have access.
    """
    farm_service = FarmService(db)
    farm = await farm_service.get_by_id(id)

    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")

    if farm.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{current_user.username} does not have access to this farm.",
        )

    return farm


CurrentFarm = Annotated[Farm, Depends(get_farm)]


async def get_farmland(
    db: SessionDep,
    current_farm: CurrentFarm,
    number: Annotated[int, Path(title="The number of the farmland to get")],
) -> Farmland | None:
    """
    dependency to get the current farmland by its number or return
    a 404 if it doesn't exist.
    :param: db: database dependency.
    :param current_farm: the farm requested with the farmland.
    :param number: the number of the farmland to get
    """
    try:
        farmland_service = FarmlandService(db)
        return await farmland_service.get_farmland_by_number(number=number, farm_id=current_farm.id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farmland not found.")


CurrentFarmland = Annotated[Farmland, Depends(get_farmland)]


async def get_season(
    db: SessionDep,
    current_farm: CurrentFarm,
    number: Annotated[int, Path(title="The number of the season to get")],
) -> Season:
    """
    dependency to get the current season by its number or return
    a 404 if it doesn't exist.
    :param db: database dependency.
    :param current_farm: the farm requested with the season.
    :param number: the number of the season to get.
    """
    try:
        season_service = SeasonService(db)
        return await season_service.get_season_by_number(farm_id=current_farm.id, number=number)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Season not found.")


CurrentSeason = Annotated[Season, Depends(get_season)]


async def get_task(
    db: SessionDep,
    current_farm: CurrentFarm,
    task_id: UUID,
) -> Task | None:
    """
    dependency to get a task by its ID or return
    a 404 / 403 if it doesn't exist or not associated with a farm.
    :param current_farm: the farm requested with the field.
    :param task_id: the id of the field to get
    """
    task_service = TaskService(db)
    task = await task_service.get_task_by_id(task_id=task_id)

    if not task:
        logger.info("Unable to find task for id: '%s'...", task_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Task '{task_id}' not found."
        )

    if task.farm_id != current_farm.id:
        logger.info(
            "Found task: '%s' but task farm id (%s) does not match current farm (%s).",
            task_id,
            task.farm_id,
            current_farm.id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Task '{task_id}' does not belong to this farm.",
        )

    return task


TaskDep = Annotated[Task, Depends(get_task)]


async def get_board(
    db: SessionDep,
    current_farm: CurrentFarm,
    board_id: UUID,
) -> TaskBoard:
    """
    dependency to get a board by its ID or return a 404 / 403 if it doesn't
    exist or doesn't belong to the current farm.
    :param db: database session dependency.
    :param current_farm: the farm requested with the board.
    :param board_id: the id of the board to get.
    """
    board = await TaskBoardService(db).get_board_by_id(board_id)

    if not board:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Board '{board_id}' not found."
        )

    if board.farm_id != current_farm.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Board '{board_id}' does not belong to this farm.",
        )

    return board


CurrentBoard = Annotated[TaskBoard, Depends(get_board)]


async def get_column(
    db: SessionDep,
    current_board: CurrentBoard,
    column_id: UUID,
) -> TaskColumn:
    """
    dependency to get a column by its ID or return a 404 / 403 if it doesn't
    exist or doesn't belong to the current board.
    :param db: database session dependency.
    :param current_board: the board requested with the column.
    :param column_id: the id of the column to get.
    """
    column = await TaskBoardService(db).get_column_by_id(column_id)

    if not column:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Column '{column_id}' not found."
        )

    if column.board_id != current_board.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Column '{column_id}' does not belong to this board.",
        )

    return column


CurrentColumn = Annotated[TaskColumn, Depends(get_column)]


async def get_crop(
    db: SessionDep,
    current_farm: CurrentFarm,
    crop_id: Annotated[int, Path(title="The id of the crop to get")],
) -> Crop:
    """
    dependency to get a farm's crop by its id or return a 404 if it doesn't
    exist or belongs to a different farm.
    :param db: database session dependency.
    :param current_farm: the farm requested with the crop.
    :param crop_id: the id of the crop to get.
    """
    try:
        crop_service = CropService(db)
        return await crop_service.get_crop_by_id(current_farm.id, crop_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Crop not found.")


CurrentCrop = Annotated[Crop, Depends(get_crop)]
