from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer

from src.api.core.schema.serializers import Serializers


class TokenModel(BaseModel):
    """
    pydantic model for the claims of an access token, where the subject is the user's id.
    """

    sub: UUID
    issuer: str = Field(alias="iss")
    audience: str = Field(alias="aud")
    expires_at: datetime = Field(alias="exp")
    issued_at: datetime = Field(alias="iat")
    jwt_id: str = Field(alias="jti")

    @field_serializer("expires_at", "issued_at")
    def serialize_expires_and_issued_at_values(self, value):
        return Serializers.serialize_datetime(value)

    class Config:
        populate_by_name = True
        by_alias = True


class AccessTokenResponse(BaseModel):
    """
    Response model for a login or refresh, the refresh token is only sent in a cookie.
    """

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
