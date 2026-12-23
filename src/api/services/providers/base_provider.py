"""
Python module containing the shared interface for identity providers.
"""

from abc import ABC, abstractmethod
from typing import Any

import httpx2
from pydantic import BaseModel, ValidationError

from src.api.constants import IdentityProvider
from src.api.core.logger import logger
from src.api.core.schema.users import ProviderProfile
from src.api.exceptions.service_exceptions import ServiceUnavailableError


class OAuthProvider(ABC):
    """
    Interface for an identity provider that exchanges an authorization code for a profile.

    Provider tokens are only used to fetch the profile, never stored, returned or logged.
    """

    TIMEOUT = httpx2.Timeout(10.0, connect=5.0)
    USER_AGENT = "farmhand-api"

    provider: IdentityProvider

    @abstractmethod
    async def get_profile(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> ProviderProfile | None:
        """
        Exchange an authorisation code for the profile of the user who signed in.

        :param code: (str) the authorisation code from the provider's callback
        :param code_verifier: (str) the PKCE verifier for the authorisation request
        :param redirect_uri: (str) the redirect URI used in the authorisation request
        :return: (ProviderProfile | None) the normalised profile, or None if the code is refused
        :raises ServiceUnavailableError: if the provider is unreachable or unusable.
        """

    def _client(self) -> httpx2.AsyncClient:
        """
        Create an HTTP client with timeouts that never follows redirects.

        :return: (httpx2.AsyncClient) the client
        """
        return httpx2.AsyncClient(
            timeout=self.TIMEOUT,
            follow_redirects=False,
            headers={"User-Agent": self.USER_AGENT},
        )

    async def _send[T: BaseModel](
        self, client: httpx2.AsyncClient, model: type[T], method: str, url: str, **kwargs: Any
    ) -> T:
        """
        Send a request that must return 200 and a JSON body matching a model.

        Nothing from the request or response is logged, as either can hold credentials.

        :param client: (httpx2.AsyncClient) the client to send the request with
        :param model: (type[T]) the pydantic model the body is validated against
        :param method: (str) the HTTP method
        :param url: (str) the URL to call
        :param kwargs: (Any) extra request arguments such as headers or form data
        :return: (T) the validated body
        :raises ServiceUnavailableError: if the request fails, isn't a 200 or the body is unusable.
        """
        response = await self._request(client, method, url, **kwargs)
        return self._validate(response, model)

    async def _request(
        self, client: httpx2.AsyncClient, method: str, url: str, **kwargs: Any
    ) -> httpx2.Response:
        """
        Send a request and return the response whatever its status.

        :param client: (httpx2.AsyncClient) the client to send the request with
        :param method: (str) the HTTP method
        :param url: (str) the URL to call
        :param kwargs: (Any) extra request arguments such as headers or form data
        :return: (httpx2.Response) the response
        :raises ServiceUnavailableError: if the provider can't be reached.
        """
        try:
            return await client.request(method, url, **kwargs)
        except httpx2.RequestError as exc:
            logger.warning(
                "[%s Provider]: request failed with %s", self.provider, type(exc).__name__
            )
            raise ServiceUnavailableError("The provider could not be reached") from None

    def _validate[T: BaseModel](self, response: httpx2.Response, model: type[T]) -> T:
        """
        Check a response is a 200 with a JSON body matching a model.

        :param response: (httpx2.Response) the response to check
        :param model: (type[T]) the pydantic model the body is validated against
        :return: (T) the validated body
        :raises ServiceUnavailableError: if the status is not 200 or the body is unusable.
        """
        if response.status_code != httpx2.codes.OK:
            logger.warning(
                "[%s Provider]: unexpected status %s", self.provider, response.status_code
            )
            raise ServiceUnavailableError("The provider sent an unexpected status")

        try:
            return model.model_validate_json(response.content)
        except ValidationError:
            logger.warning(
                "[%s Provider]: response did not match the expected shape", self.provider
            )
            raise ServiceUnavailableError("The provider sent an unusable response") from None
