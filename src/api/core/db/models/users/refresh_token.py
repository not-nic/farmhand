import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import UUID, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase
from src.api.core.db.models._types import UTCDateTime

if TYPE_CHECKING:
    from src.api.core.db.models import User


class RefreshToken(SqlAlchemyBase):
    """
    Database Model for a refresh token, which is replaced each time it is used.

    Attributes:
        id: the UUID of the refresh token.
        user_id: the id of the user the token was issued to.
        session_id: the login the token belongs to, shared by the tokens that replace it.
        token_hash: the SHA-256 hash of the token, which is never stored itself.
        expires_at: when the token stops working.
        session_expires_at: when the login ends however often it is refreshed.
        used_at: when the token was exchanged for a new one.
        revoked_at: when the token was revoked by a logout or token reuse.
        user: the user the token was issued to.

    Required fields when creating a new token: user_id, session_id, token_hash, expiry dates.
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_token_hash", "token_hash", unique=True),
        Index("ix_refresh_tokens_user_id_expires_at", "user_id", "expires_at"),
        Index("ix_refresh_tokens_session_id", "session_id"),
    )

    id: Mapped[UUID] = mapped_column(UUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        UUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[UUID] = mapped_column(UUID(), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    session_expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    user: Mapped[User] = relationship("User", back_populates="refresh_tokens")

    def __repr__(self) -> str:
        return f"<RefreshToken: {self.id} session {self.session_id}>"
