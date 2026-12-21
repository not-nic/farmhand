"""
Python module containing the 'DataApiService' for communicating
with the farmhand data API.
"""

import httpx2
from fastapi import status
from httpx2 import ConnectError, RequestError, Response

from src.api.core.config import settings
from src.api.core.logger import logger
from src.api.core.schema.crops import DefaultCropModel
from src.api.core.schema.maps.maps import (
    AssetResolveResponse,
    MapModel,
    MapPreviewQuery,
    MapPreviewResponse,
)
from src.api.core.schema.pagination import Page
from src.api.exceptions.farmhand_data_api_exceptions import ServiceUnavailableError


class DataApiService:
    """
    Class containing the Data API Service which is used to communicate
    with the farmhand-data-api, to get information from the game files or modhub.
    """

    def __init__(self, url: str | None = None):
        self.data_api_url = url or settings.DATA_API_URL

    async def get_maps(self, query: MapPreviewQuery) -> Page[MapPreviewResponse]:
        """
        Get a page of the lightweight map preview listing from the data-api.
        :param query: (MapPreviewQuery) the category, search and pagination to pass through.
        :return: (Page[MapPreviewResponse]) a page of map previews.
        """
        logger.debug("[Data API Service]: retrieving map preview listing from data-api")

        params = query.model_dump(exclude_none=True)
        response = await self._make_request("GET", "/maps", params=params)
        return Page[MapPreviewResponse](**response.json())

    async def get_map_by_id(self, map_id: int) -> MapModel | None:
        """
        Get a map by its ID from the data-api.
        :param map_id:
        """
        logger.debug("[Data API Service]: retrieving map from data-api with ID: %s", map_id)

        response = await self._make_request("GET", f"/maps/{map_id}")
        if response.status_code == status.HTTP_200_OK:
            return MapModel(**response.json())
        return None

    async def get_crops(self) -> list[DefaultCropModel]:
        """
        Get the default crops from the data-api, used as a fallback
        source when a map has no resolved crops.
        :return: (list[DefaultCropModel]) every default crop.
        """
        logger.debug("[Data API Service]: retrieving default crops from data-api")

        response = await self._make_request("GET", "/crops")
        return [DefaultCropModel(**crop) for crop in response.json()]

    async def resolve_asset(self, uri: str) -> AssetResolveResponse:
        """
        Resolve a 's3://' asset uri into a temporary download link via the data-api.
        :param uri: The asset uri to resolve.
        :return: (AssetResolveResponse) the resolved url and its expiry.
        """
        logger.debug("[Data API Service]: resolving asset uri: %s", uri)

        response = await self._make_request("GET", "/assets/resolve", params={"uri": uri})
        return AssetResolveResponse(**response.json())

    async def _make_request(
        self, method: str, endpoint: str, params: dict | None = None
    ) -> Response:
        """
        Reusable HTTP request method using httpx2.
        :param method: HTTP method as a string (e.g. "GET").
        :param endpoint: Endpoint to hit (e.g. "/maps/1").
        :param params: Optional query parameters.
        :return: JSON response as dict.
        """
        url = f"{self.data_api_url}{endpoint}"
        async with httpx2.AsyncClient() as client:
            try:
                return await client.request(method, url, params=params)
            except ConnectError as exc:
                logger.error("[Data API Service]: Connection failed to %s: %s", url, exc)
                raise ServiceUnavailableError("farmhand-data-api is unreachable.") from exc
            except RequestError as exc:
                logger.error("[Data API Service]: Request error for %s: %s", url, exc)
                raise ServiceUnavailableError("Request to farmhand-data-api failed.") from exc
