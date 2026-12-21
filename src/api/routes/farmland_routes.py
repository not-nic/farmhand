"""
API Routes for a farm's farmlands.

Routes:
- GET /farms/{id}/farmlands: Get all farmlands for a farm, with optional 'owned' and
      'type' filters.
- GET /farms/{id}/farmlands/{number}: Get a farmland by its number.
- PATCH /farms/{id}/farmlands/{number}: Update a farmland's name and work state.
- POST /farms/{id}/farmlands/{number}/purchase: Purchase an unowned farmland.
- POST /farms/{id}/farmlands/{number}/sell: Sell an owned farmland.
- GET /farms/{id}/farmlands/{number}/history: Get a farmland's crop history.
- POST /farms/{id}/farmlands/{number}/combine: Combine farmlands into this (main) farmland.
- POST /farms/{id}/farmlands/{number}/uncombine: Uncombine farmlands from this (main) farmland.

Dependencies:
- CurrentUser: Fetches the current authenticated user.
- CurrentFarm: Fetches the Farm for the given farm_id.
- CurrentFarmland: Fetches the Farmland for the given number.
- SessionDep: Database session object
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status

from src.api.constants import FarmlandType
from src.api.core.dependencies import CurrentFarm, CurrentFarmland, SessionDep
from src.api.core.schema.farmlands import (
    FarmlandCombineRequest,
    FarmlandUncombineRequest,
    FarmlandUpdate,
)
from src.api.core.schema.seasons import FarmlandHistoryEntry
from src.api.services.farmland_service import FarmlandService

router = APIRouter(prefix="/farms/{id}/farmlands", tags=["Farmlands"])


@router.get("", response_model=None, status_code=status.HTTP_200_OK)
async def get_farmlands(
    db: SessionDep,
    current_farm: CurrentFarm,
    owned: bool | None = None,
    farmland_type: Annotated[FarmlandType | None, Query(alias="type")] = None,
) -> dict:
    """
    Get all farmlands associated with a farm.
    :param db: database session dependency
    :param current_farm: the farm for the logged-in user
    :param owned: filter to only owned (True) or unowned (False) farmlands.
    :param farmland_type: filter to only farmlands of this type.
    :return: (FarmlandsResponse) of farmland information and the amount of farmlands.
    """
    farmland_service = FarmlandService(db)
    return await farmland_service.get_all_farmlands(
        current_farm, owned=owned, farmland_type=farmland_type
    )


@router.get("/{number}", status_code=status.HTTP_200_OK)
async def get_farmland_by_number(
    number: Annotated[int, Path(title="The number of the farmland to get")],
    farmland: CurrentFarmland,
) -> dict:
    """
    Get farmland by its number.
    :param number: the number of the farmland to get
    :param farmland: the farmland to get all details for
    :return: (FarmlandResponse) the farmland's details.
    """
    return FarmlandService.get_farmland_details(farmland).model_dump(exclude_none=True)


@router.patch("/{number}", status_code=status.HTTP_204_NO_CONTENT)
async def update_farmland(
    number: Annotated[int, Path(title="The number of the farmland to update")],
    db: SessionDep,
    farmland: CurrentFarmland,
    farmland_update: FarmlandUpdate,
) -> None:
    """
    Update a farmland's name and work state.
    :param number: the number of the farmland to update
    :param db: database session dependency
    :param farmland: the farmland to update
    :param farmland_update: the update farmland request model
    """
    farmland_service = FarmlandService(db)
    await farmland_service.update_farmland(farmland, farmland_update)


@router.post("/{number}/purchase", status_code=status.HTTP_204_NO_CONTENT)
async def purchase_farmland(
    number: Annotated[int, Path(title="The number of the farmland to purchase")],
    db: SessionDep,
    farmland: CurrentFarmland,
) -> None:
    """
    Purchase an unowned farmland.
    :param number: the number of the farmland to purchase
    :param db: database session dependency
    :param farmland: the farmland to purchase
    :raises: HTTPException 409 if the farmland is already owned.
    """
    try:
        farmland_service = FarmlandService(db)
        await farmland_service.purchase_farmland(farmland)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/{number}/sell", status_code=status.HTTP_204_NO_CONTENT)
async def sell_farmland(
    number: Annotated[int, Path(title="The number of the farmland to sell")],
    db: SessionDep,
    farmland: CurrentFarmland,
) -> None:
    """
    Sell an owned farmland.
    :param number: the number of the farmland to sell
    :param db: database session dependency
    :param farmland: the farmland to sell
    :raises: HTTPException 409 if the farmland is not owned.
    """
    try:
        farmland_service = FarmlandService(db)
        await farmland_service.sell_farmland(farmland)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{number}/history",
    response_model=list[FarmlandHistoryEntry],
    status_code=status.HTTP_200_OK,
)
async def get_farmland_history(
    number: Annotated[int, Path(title="the number of the farmland to retrieve its history.")],
    db: SessionDep,
    farmland: CurrentFarmland,
) -> list[FarmlandHistoryEntry]:
    """
    Get a farmland's crop history: its cards across every season, newest first.
    :param db: Database session dependency
    :param farmland: the farmland to get history for
    :return: a list of history entries.
    """
    farmland_service = FarmlandService(db)
    return await farmland_service.get_history(farmland)


@router.post("/{number}/combine", status_code=status.HTTP_200_OK)
async def combine_farmlands(
    number: Annotated[int, Path(title="The number of the main farmland to combine into")],
    db: SessionDep,
    farmland: CurrentFarmland,
    combine_request: FarmlandCombineRequest,
) -> dict:
    """
    Combine farmlands into this (main) farmland.
    :param number: The number of the main farmland to combine into
    :param db: database session dependency
    :param farmland: the main farmland the others are combined into
    :param combine_request: the numbers of the farmlands to combine in
    :return: (FarmlandResponse) the updated main farmland.
    :raises: HTTPException 404 if a listed farmland number doesn't exist, 409
        if the combination is invalid (unowned, already combined, etc).
    """
    try:
        farmland_service = FarmlandService(db)
        main_farmland = await farmland_service.combine_farmlands(
            farmland, combine_request.farmland_numbers
        )
        return FarmlandService.get_farmland_details(main_farmland).model_dump(exclude_none=True)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/{number}/uncombine", status_code=status.HTTP_200_OK)
async def uncombine_farmlands(
    number: Annotated[int, Path(title="The number of the main farmland to uncombine from")],
    db: SessionDep,
    farmland: CurrentFarmland,
    uncombine_request: FarmlandUncombineRequest | None = None,
) -> dict:
    """
    Uncombine farmlands from this (main) farmland. No body, or an empty list
    of farmland numbers, splits the whole group.
    :param number: The number of the main farmland to uncombine from
    :param db: database session dependency
    :param farmland: the main farmland to release members from
    :param uncombine_request: the (optional) numbers of the members to release
    :return: (FarmlandResponse) the updated main farmland.
    :raises: HTTPException 409 if the farmland has no members, or a listed
        number isn't a member of its group.
    """
    farmland_numbers = uncombine_request.farmland_numbers if uncombine_request else None
    try:
        farmland_service = FarmlandService(db)
        main_farmland = await farmland_service.uncombine_farmlands(farmland, farmland_numbers)
        return FarmlandService.get_farmland_details(main_farmland).model_dump(exclude_none=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
