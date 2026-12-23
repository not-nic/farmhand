import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import UUID, Boolean, DateTime, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farm, RefreshToken, UserIdentity


class User(SqlAlchemyBase):
    """
    Database Model for the User.

    Attributes:
        id: the UUID of the user.
        username: the display name of the user, unique only among password accounts.
        email_address: the email address of the user, if they have one.
        avatar_url: the URL of the user's profile picture, if they have one.
        password: the hashed password of the user.
        name: the name of the user.
        created_at: the timestamp the user was created.
        is_active: boolean for if the user is active.
        identities: the identity provider accounts (e.g. GitHub) linked to the user.
        refresh_tokens: the refresh tokens issued to the user.

    Required fields when creating a new user: username, name.
    """

    __tablename__ = "users"

    __table_args__ = (
        Index(
            "uq_users_username_password_account",
            "username",
            unique=True,
            postgresql_where=text("password IS NOT NULL"),
            sqlite_where=text("password IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(UUID(), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(255), nullable=False)
    email_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    farms: Mapped[list[Farm]] = relationship("Farm", back_populates="user", cascade="all, delete")
    identities: Mapped[list[UserIdentity]] = relationship(
        "UserIdentity", back_populates="user", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def has_password(self) -> bool:
        """
        Whether the user is a password account, not an identity provider one.
        """
        return self.password is not None

    def __repr__(self):
        return f"<User: {self.username}>"
