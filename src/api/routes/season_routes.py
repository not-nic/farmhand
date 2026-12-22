"""
API Routes for a farm's seasons and their cards.

Routes:
- GET /farms/{id}/seasons: Get all seasons for a farm, ordered by number.
- POST /farms/{id}/seasons: Create the planned 'next year' season.
- GET /farms/{id}/seasons/{number}: Get a season and its board.
- POST /farms/{id}/seasons/{number}/start: Start a planned season.
- GET /farms/{id}/seasons/{number}/farmlands/{farmland_number}: Get a single card.
- PUT /farms/{id}/seasons/{number}/farmlands/{farmland_number}: Update (or create) a card.
- GET /farms/{id}/seasons/{number}/metrics: Get a season's metrics.

Dependencies:
- CurrentFarm: Fetches the Farm for the given farm_id.
- CurrentSeason: Fetches the Season for the given number.
- SessionDep: Database session object
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentFarm, CurrentSeason, SessionDep
from src.api.core.schema.seasons import (
    SeasonBoardResponse,
    SeasonFarmlandCardResponse,
    SeasonFarmlandUpdate,
    SeasonMetricsResponse,
    SeasonResponse,
    SeasonsResponse,
    SeasonStartRequest,
)
from src.api.services.season_service import SeasonService

router = APIRouter(prefix="/farms/{id}/seasons", tags=["Seasons"])


@router.get("", response_model=SeasonsResponse, status_code=status.HTTP_200_OK)
async def get_seasons(db: SessionDep, current_farm: CurrentFarm) -> SeasonsResponse:
    """
    Get all seasons for a farm, ordered by number.
    :param db: database session dependency
    :param current_farm: the farm to get seasons for
    :return: (SeasonsResponse) the farm's seasons and their count.
    """
    season_service = SeasonService(db)
    seasons = await season_service.get_seasons(current_farm.id)
    return SeasonsResponse(
        seasons=[SeasonResponse.model_validate(season) for season in seasons], count=len(seasons)
    )


@router.post("", response_model=SeasonResponse, status_code=status.HTTP_201_CREATED)
async def create_planned_season(db: SessionDep, current_farm: CurrentFarm) -> SeasonResponse:
    """
    Create the planned 'next year' season for a farm, with cards for every
    currently owned farmland.
    :param db: database session dependency
    :param current_farm: the farm to create the planned season for
    :return: (SeasonResponse) the newly created planned season.
    :raises: HTTPException 409 if the farm already has a planned season.
    """
    try:
        season_service = SeasonService(db)
        season = await season_service.create_planned_season(current_farm)
        return SeasonResponse.model_validate(season)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{number}",
    response_model=SeasonBoardResponse,
    status_code=status.HTTP_200_OK,
)
async def get_season_board(
    number: Annotated[int, Path(title="The number of the season to get")],
    db: SessionDep,
    season: CurrentSeason,
) -> SeasonBoardResponse:
    """
    Get a season and its board, i.e. every card.
    :param number: the number of the season to get
    :param db: database session dependency
    :param season: the season to get the board for
    :return: (SeasonBoardResponse) the season and its cards.
    """
    season_service = SeasonService(db)
    cards = await season_service.get_board(season)
    return SeasonBoardResponse(**SeasonResponse.model_validate(season).model_dump(), cards=cards)


@router.post("/{number}/start", status_code=status.HTTP_204_NO_CONTENT)
async def start_season(
    number: Annotated[int, Path(title="The number of the season to start")],
    db: SessionDep,
    current_farm: CurrentFarm,
    season: CurrentSeason,
    start_request: SeasonStartRequest | None = None,
) -> None:
    """
    Start a planned season: completes the current active season (if any) and
    activates this one, creating cards for any owned farmland without one.
    :param number: the number of the season to start
    :param db: database session dependency
    :param current_farm: the farm the season belongs to
    :param season: the (planned) season to start
    :param start_request: optional request, to mark the active season's unfinished cards harvested
    :raises: HTTPException 409 if the season isn't planned.
    """
    try:
        season_service = SeasonService(db)
        await season_service.start_season(
            current_farm, season, start_request.harvest_remaining if start_request else False
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{number}/farmlands/{farmland_number}",
    response_model=SeasonFarmlandCardResponse,
    status_code=status.HTTP_200_OK,
)
async def get_season_farmland_card(
    number: Annotated[int, Path(title="The number of the season")],
    db: SessionDep,
    season: CurrentSeason,
    farmland_number: int,
) -> SeasonFarmlandCardResponse:
    """
    Get a single card on a season's board by its farmland number.
    :param number: the number of the season
    :param db: database session dependency
    :param season: the season the card belongs to
    :param farmland_number: the number of the farmland
    :return: (SeasonFarmlandCardResponse) the card.
    :raises: HTTPException 404 if the farmland or its card doesn't exist.
    """
    try:
        season_service = SeasonService(db)
        return await season_service.get_card(season, farmland_number)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.put(
    "/{number}/farmlands/{farmland_number}",
    response_model=SeasonFarmlandCardResponse,
    status_code=status.HTTP_200_OK,
)
async def update_season_farmland_card(
    number: Annotated[int, Path(title="The number of the season")],
    db: SessionDep,
    season: CurrentSeason,
    farmland_number: int,
    card_update: SeasonFarmlandUpdate,
) -> SeasonFarmlandCardResponse:
    """
    Update a season's card for a farmland, creating it first if the farmland
    is owned but doesn't have one yet.
    :param number: the number of the season
    :param db: database session dependency
    :param season: the season the card belongs to
    :param farmland_number: the number of the farmland
    :param card_update: the update request model
    :return: (SeasonFarmlandCardResponse) the updated card.
    :raises: HTTPException 404 if the farmland or crop type doesn't exist, 409 if
    the season is completed or the farmland isn't owned.
    """
    try:
        season_service = SeasonService(db)
        return await season_service.update_card(season, farmland_number, card_update)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{number}/metrics",
    response_model=SeasonMetricsResponse,
    status_code=status.HTTP_200_OK,
)
async def get_season_metrics(
    number: Annotated[int, Path(title="The number of the season to get metrics for")],
    db: SessionDep,
    season: CurrentSeason,
) -> SeasonMetricsResponse:
    """
    Get a season's metrics: total/farmed area, crop split and estimate totals.
    :param number: the number of the season to get metrics for
    :param db: database session dependency
    :param season: the season to get metrics for
    :return: (SeasonMetricsResponse) the season's metrics.
    """
    season_service = SeasonService(db)
    return await season_service.get_metrics(season)
