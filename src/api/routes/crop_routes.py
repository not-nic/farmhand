"""
API Routes for crops and crop estimates.

Routes:
    - GET /crops: Get all crops.
    - GET /crops/{type}: Get a single crop by its type.
    - GET /crops/{type}/estimates: Get estimates for a crop on a farmland.

Dependencies:
    - CurrentUser: Fetches the current authenticated user.
    - SessionDep: Database session object
"""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from src.api.core.dependencies import CurrentUser, SessionDep
from src.api.core.repositories import CropRepository, FarmlandRepository
from src.api.core.schema.crops import CropResponse, CropsResponse
from src.api.core.schema.farmlands.metrics import MetricsResponseModel
from src.api.services.metrics import MetricService

router = APIRouter(prefix="/crops", tags=["Crops"])


@router.get("", response_model=CropsResponse, status_code=status.HTTP_200_OK)
async def get_crops(current_user: CurrentUser, db: SessionDep) -> CropsResponse:
    """
    Get all crops.
    :param current_user: the current authenticated user.
    :param db: database session dependency
    :return: (CropsResponse) all crops and their count.
    """
    crops = CropRepository(db).all()
    crop_responses = [CropResponse(**crop.to_dict()) for crop in crops]
    return CropsResponse(crops=crop_responses, count=len(crop_responses))


@router.get("/{type}", response_model=CropResponse, status_code=status.HTTP_200_OK)
async def get_crop_by_type(current_user: CurrentUser, db: SessionDep, type: str) -> CropResponse:
    """
    Get a single crop by its type.
    :param current_user: the current authenticated user.
    :param db: database session dependency
    :param type: the crop type to get, e.g. 'Wheat'.
    :return: (CropResponse) the crop.
    :raises: HTTPException 404 if the crop type doesn't exist.
    """
    crop = CropRepository(db).get_by_type(type)

    if not crop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Crop '{type}' not found."
        )

    return CropResponse(**crop.to_dict())


@router.get(
    "/{type}/estimates", response_model=MetricsResponseModel, status_code=status.HTTP_200_OK
)
async def get_crop_estimates(
    current_user: CurrentUser, db: SessionDep, type: str, farmland_id: UUID
) -> MetricsResponseModel:
    """
    Get yield, harvest value, seed, fertilizer and income estimates for a crop on a farmland.
    :param current_user: the current authenticated user.
    :param db: database session dependency
    :param type: the crop type to estimate, e.g. 'Wheat'.
    :param farmland_id: the UUID of the farmland to estimate for.
    :return: (MetricsResponseModel) the combined estimates.
    :raises: HTTPException 404 if the farmland or crop type doesn't exist, 403 if
    the farmland's farm isn't owned by the current user.
    """
    farmland = FarmlandRepository(db).get_by_id(farmland_id)
    if not farmland:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farmland not found.")

    if farmland.farm.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{current_user.username} does not have access to this farmland.",
        )

    crop = CropRepository(db).get_by_type(type)
    if not crop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Crop '{type}' not found."
        )

    metric_service = MetricService(db)
    return await metric_service.build_estimates(farmland, crop)
