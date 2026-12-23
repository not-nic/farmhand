"""
API Routes for Authentication using either username and password
or an identity provider such as GitHub.

This module defines the authentication routes for logging in users with their
username and password or with the authorisation code of an identity provider. A login
returns an access token and sets the refresh token in an HttpOnly cookie.

Routes:
    - POST /auth/login: Log in using a username and password.
    - POST /auth/refresh: Swap the refresh token cookie for a new access token and refresh token.
    - POST /auth/{provider}/callback: Exchange a provider's authorisation code for a session.
    - POST /auth/logout: Revoke the session and delete the refresh token cookie.

Dependencies:
    - SessionDep: Database session object
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Path, Response, status
from fastapi.responses import JSONResponse

from src.api.constants import IdentityProvider
from src.api.core.config import settings
from src.api.core.dependencies import SessionDep
from src.api.core.schema.login import LoginRequest
from src.api.core.schema.users import AccessTokenResponse, ProviderCallbackRequest
from src.api.exceptions.service_exceptions import ServiceUnavailableError
from src.api.services.auth import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
    InvalidRedirectUriError,
    InvalidRefreshTokenError,
    IssuedTokens,
)

router = APIRouter(prefix="/auth", tags=["Auth"])

REFRESH_COOKIE_NAME = "farmhand_refresh"
REFRESH_COOKIE_PATH = f"{settings.API_V1_STR}/auth"
REFRESH_COOKIE_SETTINGS = {
    "httponly": True,
    "secure": True,
    "samesite": "lax",
    "path": REFRESH_COOKIE_PATH,
}


def set_refresh_cookie(response: Response, tokens: IssuedTokens) -> None:
    """
    Set the refresh token cookie, which expires with the token.

    :param response: (Response) the response to set the cookie on
    :param tokens: (IssuedTokens) the tokens of the started or refreshed session
    """
    max_age = int((tokens.refresh_expires_at - datetime.now(UTC)).total_seconds())
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=tokens.refresh_token,
        max_age=max(max_age, 0),
        expires=tokens.refresh_expires_at,
        **REFRESH_COOKIE_SETTINGS,
    )


def delete_refresh_cookie(response: Response) -> None:
    """
    Delete the refresh token cookie.

    :param response: (Response) the response to clear the cookie on
    """
    response.delete_cookie(key=REFRESH_COOKIE_NAME, **REFRESH_COOKIE_SETTINGS)


def token_response(tokens: IssuedTokens, response: Response) -> AccessTokenResponse:
    """
    Set the refresh cookie and no-store header, and build the response body.

    :param tokens: (IssuedTokens) the tokens of the started or refreshed session
    :param response: (Response) the response to set the cookie and headers on
    :return: (AccessTokenResponse) the body with the access token.
    """
    set_refresh_cookie(response, tokens)
    response.headers["Cache-Control"] = "no-store"
    return AccessTokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/login", status_code=status.HTTP_200_OK)
async def login(
    login_request: LoginRequest, db: SessionDep, response: Response
) -> AccessTokenResponse:
    """
    Endpoint for logging into the service with a username and password
    :param login_request: login request pydantic model
    :param db: database session.
    :param response: response to set the refresh token cookie on.
    :return: (AccessTokenResponse) the access token.
    """
    try:
        tokens = await AuthService(db).login(login_request.username, login_request.password)
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Username or password is incorrect"
        )

    return token_response(tokens, response)


@router.post(
    "/refresh",
    status_code=status.HTTP_200_OK,
    response_model=AccessTokenResponse,
    responses={status.HTTP_401_UNAUTHORIZED: {"description": "The refresh token can't be used"}},
)
async def refresh(
    db: SessionDep,
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> AccessTokenResponse | JSONResponse:
    """
    Swap the refresh token cookie for a new access token and refresh token.
    :param db: database session.
    :param response: response to set the new refresh token cookie on.
    :param refresh_token: the refresh token cookie.
    :return: (AccessTokenResponse) the new access token, or a 401 that clears the cookie.
    """
    try:
        if not refresh_token:
            raise InvalidRefreshTokenError
        tokens = await AuthService(db).refresh(refresh_token)
    except InvalidRefreshTokenError:
        unauthorized = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Invalid refresh token"},
        )
        delete_refresh_cookie(unauthorized)
        return unauthorized

    return token_response(tokens, response)


@router.post(
    "/{provider}/callback",
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {"description": "The redirect URI or code can't be used"},
        status.HTTP_401_UNAUTHORIZED: {"description": "The user is not active"},
        status.HTTP_502_BAD_GATEWAY: {"description": "The provider is unavailable"},
    },
)
async def provider_callback(
    provider: Annotated[IdentityProvider, Path(title="The identity provider that redirected back")],
    callback_request: ProviderCallbackRequest,
    db: SessionDep,
    response: Response,
) -> AccessTokenResponse:
    """
    Endpoint for exchanging an identity provider's authorization code for a session.
    :param provider: the identity provider.
    :param callback_request: the code, PKCE verifier and redirect URI of the login.
    :param db: database session.
    :param response: response to set the refresh token cookie on.
    :return: (AccessTokenResponse) the access token.
    """
    try:
        tokens = await AuthService(db).login_with_provider(
            provider,
            callback_request.code,
            callback_request.code_verifier,
            callback_request.redirect_uri,
        )
    except InvalidRedirectUriError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Redirect URI is not allowed"
        )
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The sign in code was rejected"
        )
    except ServiceUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="The sign in provider is unavailable"
        )
    except InactiveUserError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is not active")

    return token_response(tokens, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    db: SessionDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> Response:
    """
    Endpoint to revoke the session of the refresh token cookie and delete the cookie.
    :param db: database session.
    :param refresh_token: the refresh token cookie.
    :return: 204 No content after the user has logged out.
    """
    await AuthService(db).logout(refresh_token)

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    delete_refresh_cookie(response)
    return response
