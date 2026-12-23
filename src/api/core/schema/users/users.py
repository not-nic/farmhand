"""
Python module containing pydantic models for Users.
"""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class UserCreate(BaseModel):
    """
    Request model for creating a new user.
    """

    username: str
    email_address: str
    password: str
    name: str


class GithubUser(BaseModel):
    """
    Pydantic model for a user that has authenticated with GitHub.
    """

    id: int
    username: str = Field(alias="login")
    name: str | None = None
    email: str | None = None
    avatar_url: str | None = None

    @model_validator(mode="after")
    def default_name_to_username(self):
        """
        Use the username as the name if GitHub has no display name.
        :return: GithubUser Pydantic model.
        """
        self.name = self.name or self.username
        return self

    class Config:
        populate_by_name = True


class UserResponse(BaseModel):
    """
    Response model for the current logged-in user's details.
    """

    email: str | None
    username: str
    name: str
    avatar_url: str | None
    created_at: datetime


class UserCreatedResponse(BaseModel):
    """
    Response model for a successfully created user.
    """

    message: str
