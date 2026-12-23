"""
Python module containing pydantic models for the responses of the GitHub API.
"""

from pydantic import BaseModel, ConfigDict, Field, RootModel


class GithubTokenResponse(BaseModel):
    """
    Response of the token endpoint, which holds either an access token or an error.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str | None = Field(default=None, repr=False)
    error: str | None = None


class GithubUserResponse(BaseModel):
    """
    The fields used from GitHub's response for the authenticated user.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    id: int
    login: str
    name: str | None = None
    avatar_url: str | None = None


class GithubEmail(BaseModel):
    """
    An email address of the authenticated GitHub user.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    email: str
    primary: bool
    verified: bool


class GithubEmails(RootModel[list[GithubEmail]]):
    """
    GitHub's response for the authenticated user's email addresses.
    """

    model_config = ConfigDict(hide_input_in_errors=True)
