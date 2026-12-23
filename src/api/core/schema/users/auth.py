from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer

from src.api.core.schema.serializers import Serializers


class TokenModel(BaseModel):
    """
    pydantic model for the JWT Token used in the username/password login and GitHub
    authentication, where the subject is always the Farmhand user's id.
    """

    sub: UUID
    expires_at: datetime = Field(alias="exp")
    issued_at: datetime = Field(alias="iat")

    @field_serializer("expires_at", "issued_at")
    def serialize_expires_and_issued_at_values(self, value):
        return Serializers.serialize_datetime(value)

    class Config:
        populate_by_name = True
        by_alias = True
