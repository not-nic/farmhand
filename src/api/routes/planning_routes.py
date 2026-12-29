"""
API Routes for a farm's seasons planning table and drawer.

Routes:
- GET /farms/{id}/seasons/{number}/plan: Get a season's planning table.
- GET /farms/{id}/seasons/{number}/farmlands/{farmland_number}/plan: Get a
      farmland's planning drawer for a season.
- PUT /farms/{id}/seasons/{number}/farmlands/{farmland_number}/nitrogen: Update
      a farmland's nitrogen plan for a season.
- POST /farms/{id}/seasons/{number}/farmlands/{farmland_number}/events: Record
      a field event against a farmland's season.
- DELETE /farms/{id}/seasons/{number}/farmlands/{farmland_number}/events/{event_id}:
      Delete a recorded field event.

Dependencies:
- CurrentFarm: Fetches the Farm for the given farm_id.
- CurrentSeason: Fetches the Season for the given number.
- SessionDep: Database session object
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentSeason, SessionDep
from src.api.core.schema.seasons import (
    EventCreateRequest,
    FarmlandPlanResponse,
    NitrogenPlanResponse,
    NitrogenPlanUpdate,
    SeasonPlanResponse,
)
from src.api.services.planning import (
    NitrogenPlanLockedError,
    NitrogenPlanService,
    SeasonPlanService,
)

router = APIRouter(prefix="/farms/{id}/seasons", tags=["Seasons Planning"])


@router.get(
    "/{number}/plan",
    response_model=SeasonPlanResponse,
    status_code=status.HTTP_200_OK,
)
async def get_season_plan(
    number: Annotated[int, Path(title="The number of the season to get the plan for")],
    db: SessionDep,
    season: CurrentSeason,
) -> SeasonPlanResponse:
    """
    Get a season's planning table: one row per farmland, with its flags.
    :param number: the number of the season to get the plan for
    :param db: database session dependency
    :param season: the season to get the plan for
    :return: (SeasonPlanResponse) the season's planning table.
    """
    return await SeasonPlanService.from_db(db).build_season_plan(season)


@router.get(
    "/{number}/farmlands/{farmland_number}/plan",
    response_model=FarmlandPlanResponse,
    status_code=status.HTTP_200_OK,
)
async def get_farmland_plan(
    number: Annotated[int, Path(title="The number of the season")],
    farmland_number: Annotated[int, Path(title="The number of the farmland")],
    db: SessionDep,
    season: CurrentSeason,
) -> FarmlandPlanResponse:
    """
    Get a farmland's planning drawer for a season.
    :param number: the number of the season
    :param farmland_number: the number of the farmland
    :param db: database session dependency
    :param season: the season the drawer belongs to
    :return: (FarmlandPlanResponse) the farmland's drawer.
    :raises: HTTPException 404 if the farmland or its season doesn't exist.
    """
    try:
        return await SeasonPlanService.from_db(db).build_farmland_plan(season, farmland_number)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.put(
    "/{number}/farmlands/{farmland_number}/nitrogen",
    response_model=NitrogenPlanResponse,
    status_code=status.HTTP_200_OK,
)
async def update_nitrogen_plan(
    number: Annotated[int, Path(title="The number of the season")],
    farmland_number: Annotated[int, Path(title="The number of the farmland")],
    db: SessionDep,
    season: CurrentSeason,
    nitrogen_update: NitrogenPlanUpdate,
) -> NitrogenPlanResponse:
    """
    Update a farmland's nitrogen plan for a season.

    :param number: (int) the number of the season.
    :param farmland_number: (int) the number of the farmland.
    :param db: (SessionDep) the database session dependency.
    :param season: (CurrentSeason) the season the plan belongs to.
    :param nitrogen_update: (NitrogenPlanUpdate) the nitrogen plan update request.
    :return: (NitrogenPlanResponse) the recomputed nitrogen plan.
    :raises: HTTPException 404 if the farmland's season doesn't exist, 409 if a spread pass would change, 422 if a pass is invalid.
    """
    try:
        season_farmland = await SeasonPlanService.from_db(db).get_season_farmland(
            season, farmland_number
        )
        return await NitrogenPlanService.from_db(db).update(season_farmland, nitrogen_update)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except NitrogenPlanLockedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.post(
    "/{number}/farmlands/{farmland_number}/events",
    response_model=FarmlandPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_season_farmland_event(
    number: Annotated[int, Path(title="The number of the season")],
    farmland_number: Annotated[int, Path(title="The number of the farmland")],
    db: SessionDep,
    season: CurrentSeason,
    event_request: EventCreateRequest,
) -> FarmlandPlanResponse:
    """
    Record a field event against a farmland's season.

    :param number: (int) the number of the season.
    :param farmland_number: (int) the number of the farmland.
    :param db: (SessionDep) the database session dependency.
    :param season: (CurrentSeason) the season the event is recorded in.
    :param event_request: (EventCreateRequest) the event to record.
    :return: (FarmlandPlanResponse) the farmland's refreshed plan.
    :raises: HTTPException 404 if the farmland's season or the pass doesn't exist, 409 if the event can't be recorded.
    """
    try:
        return await SeasonPlanService.from_db(db).create_event(
            season,
            farmland_number,
            event_request.kind,
            event_request.pass_id,
            event_request.pass_number,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.delete(
    "/{number}/farmlands/{farmland_number}/events/{event_id}",
    response_model=FarmlandPlanResponse,
    status_code=status.HTTP_200_OK,
)
async def delete_season_farmland_event(
    number: Annotated[int, Path(title="The number of the season")],
    farmland_number: Annotated[int, Path(title="The number of the farmland")],
    event_id: Annotated[UUID, Path(title="The id of the event to delete")],
    db: SessionDep,
    season: CurrentSeason,
) -> FarmlandPlanResponse:
    """
    Delete a recorded field event, undoing the flag or spread pass it set.

    :param number: (int) the number of the season.
    :param farmland_number: (int) the number of the farmland.
    :param event_id: (UUID) the id of the event to delete.
    :param db: (SessionDep) the database session dependency.
    :param season: (CurrentSeason) the season the event is recorded in.
    :return: (FarmlandPlanResponse) the farmland's refreshed plan.
    :raises: HTTPException 404 if the farmland's season or the event doesn't exist, 409 if the farmland can't record work.
    """
    try:
        return await SeasonPlanService.from_db(db).delete_event(season, farmland_number, event_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
