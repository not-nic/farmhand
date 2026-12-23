import uuid
from typing import TYPE_CHECKING

from sqlalchemy import UUID, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import User


class UserIdentity(SqlAlchemyBase):
    """
    Database Model for an identity provider account (e.g. GitHub) linked to a user.

    Attributes:
        id: the UUID of the identity.
        user_id: the id of the user the identity belongs to.
        provider: the identity provider, see IdentityProvider.
        provider_user_id: the user's id at the provider, as a string.
        user: the user the identity belongs to.

    Required fields when creating a new identity: provider, provider_user_id.
    """

    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id", name="uq_user_identities_provider_user"),
    )

    id: Mapped[UUID] = mapped_column(UUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        UUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_user_id: Mapped[str] = mapped_column(String(255), nullable=False)

    user: Mapped[User] = relationship("User", back_populates="identities")

    def __repr__(self):
        return f"<UserIdentity: {self.provider} {self.provider_user_id}>"
