"""
Unit Tests for the Maps proxy API Routes.
"""

import pytest
from fastapi import status

from src.api.core.config import settings
from src.api.exceptions.farmhand_data_api_exceptions import ServiceUnavailableError


class TestMapRoutes:
    url = f"{settings.API_V1_STR}/maps"
    resolve_url = f"{settings.API_V1_STR}/assets/resolve"

    def test_get_maps(self, client, session, httpserver):
        """
        Test that the map preview listing is proxied from the data-api.
        """
        mock_response = {
            "items": [
                {
                    "id": 1,
                    "name": "custom-map-1",
                    "category": "European Maps",
                    "author": "Simon Pegg",
                    "version": "1.0.0.0",
                    "release_date": "2025-03-11",
                    "tagline": None,
                    "width": 2048,
                    "height": 2048,
                    "icon_uri": "s3://farmhand/custom-map-1/icon.png",
                    "overview_uri": "s3://farmhand/custom-map-1/overview.png",
                    "farmland_count": 3,
                    "starting_farmland_count": 1,
                }
            ],
            "total": 1,
            "limit": 25,
            "offset": 0,
        }
        httpserver.expect_request("/maps", method="GET").respond_with_json(mock_response)

        result = client.get(self.url)

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == mock_response

    def test_get_maps_passes_category_through(self, client, session, httpserver):
        """
        Test that the query parameters are passed through to the data-api.
        """
        params = {"category": "European Maps", "search": "green", "limit": "10", "offset": "20"}
        page = {"items": [], "total": 0, "limit": 10, "offset": 20}
        httpserver.expect_request("/maps", method="GET", query_string=params).respond_with_json(
            page
        )

        result = client.get(self.url, params=params)
        assert result.json() == page

    @pytest.mark.parametrize(
        "params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"unknown": "value"}]
    )
    def test_get_maps_rejects_invalid_query_params(self, client, session, params: dict):
        """
        Test that a 422 is returned when a query param is out of range or unknown.

        :param client: (TestClient) FastAPI test client fixture
        :param session: (str | None) the unit test user's session token fixture
        :param params: (dict) the query params to send
        """
        result = client.get(self.url, params=params)
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_get_maps_returns_503_when_data_api_unreachable(self, client, session, mocker):
        """
        Test that a 503 is returned when the data-api is unreachable.
        """
        mocker.patch(
            "src.api.routes.map_routes.DataApiService.get_maps",
            side_effect=ServiceUnavailableError,
        )

        result = client.get(self.url)
        assert result.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    def test_get_map_by_id(self, client, session, mock_map_response):
        """
        Test that the full map details are proxied from the data-api.
        """
        _, mock_response = mock_map_response

        result = client.get(f"{self.url}/{mock_response['id']}")

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["id"] == mock_response["id"]
        assert result.json()["name"] == mock_response["name"]
        assert len(result.json()["farmlands"]) == len(mock_response["farmlands"])

    def test_get_map_by_id_that_does_not_exist_returns_404(self, client, session, httpserver):
        """
        Test that requesting an unknown map id returns a 404.
        """
        httpserver.expect_request("/maps/999999", method="GET").respond_with_json(
            {"detail": "Not found"}, status=404
        )

        result = client.get(f"{self.url}/999999")
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_map_by_id_returns_503_when_data_api_unreachable(self, client, session, mocker):
        """
        Test that a 503 is returned when the data-api is unreachable.
        """
        mocker.patch(
            "src.api.routes.map_routes.DataApiService.get_map_by_id",
            side_effect=ServiceUnavailableError,
        )

        result = client.get(f"{self.url}/123")
        assert result.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    def test_resolve_asset(self, client, session, httpserver):
        """
        Test that resolving an asset uri is proxied from the data-api.
        """
        mock_response = {
            "url": "https://signed.example/icon.png",
            "expires_at": "2026-01-01T00:00:00",
        }
        httpserver.expect_request("/assets/resolve", method="GET").respond_with_json(mock_response)

        result = client.get(self.resolve_url, params={"uri": "s3://farmhand/icon.png"})

        assert result.status_code == status.HTTP_200_OK
        assert result.json() == mock_response

    def test_resolve_asset_returns_503_when_data_api_unreachable(self, client, session, mocker):
        """
        Test that a 503 is returned when the data-api is unreachable.
        """
        mocker.patch(
            "src.api.routes.map_routes.DataApiService.resolve_asset",
            side_effect=ServiceUnavailableError,
        )

        result = client.get(self.resolve_url, params={"uri": "s3://farmhand/icon.png"})
        assert result.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
