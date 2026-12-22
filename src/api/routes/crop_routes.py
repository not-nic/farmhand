"""
API Routes for a farm's crops.

Routes:
- GET /farms/{id}/crops: Get all of a farm's crops, ordered by name.
- GET /farms/{id}/crops/{crop_id}: Get a crop by its id.
- POST /farms/{id}/crops: Create a custom crop.
- PATCH /farms/{id}/crops/{crop_id}: Partially update a crop's values.
- DELETE /farms/{id}/crops/{crop_id}: Delete a custom crop.
- GET /farms/{id}/crops/{crop_id}/estimates: Get estimates for a crop on one of the farm's farmlands.

Dependencies:
- CurrentFarm: Fetches the Farm for the given farm_id.
- CurrentCrop: Fetches a farm's crop for the given crop_id.
- SessionDep: Database session object
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from src.api.core.dependencies import CurrentCrop, CurrentFarm, SessionDep
from src.api.core.repositories import FarmlandRepository, SeasonRepository
from src.api.core.schema.crops import CropCreateRequest, CropResponse, CropsResponse, CropUpdate
from src.api.core.schema.farmlands.metrics import MetricsResponseModel
from src.api.services.crop_service import CropService
from src.api.services.planning import EstimateService

router = APIRouter(prefix="/farms/{id}/crops", tags=["Crops"])


@router.get("", response_model=CropsResponse, status_code=status.HTTP_200_OK)
async def get_crops(db: SessionDep, current_farm: CurrentFarm) -> CropsResponse:
    """
    Get all of a farm's crops, ordered by name.
    :param db: database session dependency.
    :param current_farm: the farm to get crops for.
    :return: (CropsResponse) the farm's crops and their count.
    """
    crops = await CropService(db).get_crops(current_farm.id)
    return CropsResponse(
        crops=[CropResponse.model_validate(crop) for crop in crops], count=len(crops)
    )


@router.get("/{crop_id}", response_model=CropResponse, status_code=status.HTTP_200_OK)
async def get_crop(
    crop_id: Annotated[int, Path(title="The id of the crop to get")],
    current_farm: CurrentFarm,
    crop: CurrentCrop,
) -> CropResponse:
    """
    Get a farm's crop by its id.
    :param crop_id: (int) the id of the crop to get.
    :param current_farm: the farm the crop belongs to.
    :param crop: the crop to get.
    :return: (CropResponse) the crop.
    """
    return CropResponse.model_validate(crop)


@router.post("", response_model=CropResponse, status_code=status.HTTP_201_CREATED)
async def create_crop(
    db: SessionDep, current_farm: CurrentFarm, crop_request: CropCreateRequest
) -> CropResponse:
    """
    Create a custom crop for a farm.
    :param db: Database session dependency.
    :param current_farm: The farm to create the crop for.
    :param crop_request: The create request.
    :return: (CropResponse) the created crop.
    :raises: HTTPException 409 if the farm already has a crop with the same
        derived fruit type, or named the same, case-insensitively.
    """
    try:
        crop = await CropService(db).create_custom_crop(current_farm.id, crop_request)
        return CropResponse.model_validate(crop)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.patch("/{crop_id}", response_model=CropResponse, status_code=status.HTTP_200_OK)
async def update_crop(
    crop_id: Annotated[int, Path(title="The id of the crop to update")],
    db: SessionDep,
    current_farm: CurrentFarm,
    crop: CurrentCrop,
    crop_update: CropUpdate,
) -> CropResponse:
    """
    Partially update a crop's values. 'Fruit_type' and 'origin' can't be changed.
    :param crop_id: (int) the id of the crop to update.
    :param db: Database session dependency.
    :param current_farm: The farm the crop belongs to.
    :param crop: The crop to update.
    :param crop_update: The update request.
    :return: (CropResponse) the updated crop.
    :raises: HTTPException 409 if the new name clashes with another of the farm's crops.
    """
    try:
        updated = await CropService(db).update_crop(crop, crop_update)
        return CropResponse.model_validate(updated)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.delete("/{crop_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_crop(
    crop_id: Annotated[int, Path(title="The id of the crop to delete")],
    db: SessionDep,
    current_farm: CurrentFarm,
    crop: CurrentCrop,
) -> None:
    """
    Delete a custom crop.
    :param crop_id: (int) the id of the crop to delete.
    :param db: Database session dependency.
    :param current_farm: The farm the crop belongs to.
    :param crop: The crop to delete.
    :raises: HTTPException 409 if the crop isn't custom, or a season card uses it.
    """
    try:
        await CropService(db).delete_crop(crop)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{crop_id}/estimates", response_model=MetricsResponseModel, status_code=status.HTTP_200_OK
)
async def get_crop_estimates(
    crop_id: Annotated[int, Path(title="The id of the crop to estimate")],
    db: SessionDep,
    current_farm: CurrentFarm,
    crop: CurrentCrop,
    farmland_number: int,
    season_number: int | None = None,
) -> MetricsResponseModel:
    """
    Get yield, harvest value, seed, fertiliser, and income estimates for a
    crop on one of the farm's farmlands, resolved by number.
    :param crop_id: (int) the id of the crop to estimate.
    :param db: Database session dependency.
    :param current_farm: The farm the crop and farmland belong to.
    :param crop: The crop to estimate.
    :param farmland_number: The number of the farmland to estimate for.
    :param season_number: (int | None) the season whose outstanding work affects the yield, the active one when None.
    :return: (MetricsResponseModel) the combined estimates.
    :raises: HTTPException 404 if the farmland or season doesn't exist on this farm.
    """
    farmland = await FarmlandRepository(db).get_farmland_by_number(farmland_number, current_farm.id)
    if not farmland:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farmland not found.")

    estimate_service = EstimateService.from_db(db)
    if season_number is None:
        return await estimate_service.build_estimates(farmland, crop)

    season = await SeasonRepository(db).get_by_number(current_farm.id, season_number)
    if not season:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Season not found.")

    outstanding = await estimate_service.season_plan.farmland_outstanding_flags(season, farmland)
    return await estimate_service.build_estimates(farmland, crop, outstanding)
