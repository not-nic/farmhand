"""
Module containing generic pagination pydantic models.
"""

from pydantic import BaseModel, ConfigDict, Field


class PaginationParams(BaseModel):
    """
    Pydantic model for offset and limit query parameters.
    """

    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    model_config = ConfigDict(extra="forbid")


class Page[T](BaseModel):
    """
    Pydantic response model for a single page of items.
    """

    items: list[T]
    total: int
    limit: int
    offset: int
