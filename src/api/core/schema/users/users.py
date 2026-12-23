"""
Python module containing pydantic models for Users.
"""

from datetime import datetime

from pydantic import BaseModel


class UserCreate(BaseModel):
    """
    Request model for creating a new user.
    """

    username: str
    email_address: str
    password: str
    name: str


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
