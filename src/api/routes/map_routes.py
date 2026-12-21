"""
API Routes that proxy maps and assets from the farmhand-data-api.

Routes:
    - GET /maps: Get a page of map previews, with optional 'category' and 'search' filters.
    - GET /maps/{id}: Get the full details of a single map.
    - GET /assets/resolve: Resolve an 's3://' asset uri into a temporary download link.

Dependencies:
    - CurrentUser: Fetches the current authenticated user.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from src.api.core.dependencies import CurrentUser
from src.api.core.schema.maps import (
    AssetResolveResponse,
    MapModel,
    MapPreviewQuery,
    MapPreviewResponse,
)
from src.api.core.schema.pagination import Page
from src.api.exceptions.farmhand_data_api_exceptions import ServiceUnavailableError
from src.api.services.data_service import DataApiService

router = APIRouter(tags=["Maps"])


@router.get("/maps", response_model=Page[MapPreviewResponse], status_code=status.HTTP_200_OK)
async def get_maps(
    current_user: CurrentUser, query: Annotated[MapPreviewQuery, Query()]
) -> Page[MapPreviewResponse]:
    """
    Get a page of the lightweight map preview listing from the data-api.
    :param current_user: the current authenticated user.
    :param query: (MapPreviewQuery) optional category and search, plus limit and offset.
    :return: (Page[MapPreviewResponse]) a page of map previews.
    :raises: HTTPException 503 if the data-api is unreachable.
    """
    try:
        data_service = DataApiService()
        return await data_service.get_maps(query)
    except ServiceUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to communicate with farmhand-data-api.",
        )


@router.get("/maps/{id}", response_model=MapModel, status_code=status.HTTP_200_OK)
async def get_map_by_id(current_user: CurrentUser, id: int) -> MapModel:
    """
    Get the full details of a single map from the data-api.
    :param current_user: The current authenticated user.
    :param id: The id of the map.
    :return: (MapModel) the full map details.
    :raises: HTTPException 404 if the map doesn't exist, 503 if the data-api is unreachable.
    """
    try:
        data_service = DataApiService()
        map_obj = await data_service.get_map_by_id(id)
    except ServiceUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to communicate with farmhand-data-api.",
        )

    if not map_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Map not found.")

    return map_obj


@router.get("/assets/resolve", response_model=AssetResolveResponse, status_code=status.HTTP_200_OK)
async def resolve_asset(current_user: CurrentUser, uri: str) -> AssetResolveResponse:
    """
    Resolve an 's3://' asset uri into a temporary download link via the data-api.
    :param current_user: The current authenticated user.
    :param uri: The asset uri to resolve.
    :return: (AssetResolveResponse) the resolved url and its expiry.
    :raises: HTTPException 503 if the data-api is unreachable.
    """
    try:
        data_service = DataApiService()
        return await data_service.resolve_asset(uri)
    except ServiceUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to communicate with farmhand-data-api.",
        )
