"""
Python module containing pydantic models for the responses of the Discord API.
"""

from pydantic import BaseModel, ConfigDict, Field


class DiscordTokenResponse(BaseModel):
    """
    Response of the token endpoint when the authorization code is accepted.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str = Field(min_length=1, repr=False)


class DiscordTokenError(BaseModel):
    """
    Error response of the token endpoint.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    error: str | None = None


class DiscordUserResponse(BaseModel):
    """
    The fields used from Discord's response for the authenticated user.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    id: str
    username: str
    global_name: str | None = None
    avatar: str | None = None
    email: str | None = None
    verified: bool | None = None
