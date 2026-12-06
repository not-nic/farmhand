"""
API Routes for a farm's farmlands.

Routes:
- GET /farms/{id}/farmlands: Get all farmlands for a farm, with optional 'owned' and
      'farmable' filters.
- GET /farms/{id}/farmlands/{number}: Get a farmland by its number.
- PATCH /farms/{id}/farmlands/{number}: Update a farmland's name and work state.
- POST /farms/{id}/farmlands/{number}/purchase: Purchase an unowned farmland.
- POST /farms/{id}/farmlands/{number}/sell: Sell an owned farmland.

Dependencies:
- CurrentUser: Fetches the current authenticated user.
- CurrentFarm: Fetches the Farm for the given farm_id.
- CurrentFarmland: Fetches the Farmland for the given number.
- SessionDep: Database session object
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentFarm, CurrentFarmland, SessionDep
from src.api.core.schema.farmlands import FarmlandUpdate
from src.api.core.schema.seasons import FarmlandHistoryEntry
from src.api.services.farmland_service import FarmlandService

router = APIRouter(prefix="/farms/{id}/farmlands", tags=["Farmlands"])


@router.get("", response_model=None, status_code=status.HTTP_200_OK)
async def get_farmlands(
    db: SessionDep,
    current_farm: CurrentFarm,
    owned: bool | None = None,
    farmable: bool | None = None,
) -> dict:
    """
    Get all farmlands associated with a farm.
    :param db: database session dependency
    :param current_farm: the farm for the logged-in user
    :param owned: filter to only owned (True) or unowned (False) farmlands.
    :param farmable: filter to only farmable (True) or unfarmable (False) farmlands.
    :return: (FarmlandsResponse) of farmland information and the amount of farmlands.
    """
    farmland_service = FarmlandService(db)
    return farmland_service.get_all_farmlands(current_farm, owned=owned, farmable=farmable)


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
    farmland_service.update_farmland(farmland, farmland_update)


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
        farmland_service.purchase_farmland(farmland)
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
        farmland_service.sell_farmland(farmland)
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
    return farmland_service.get_history(farmland)
