from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, DateTime, Enum, ForeignKey, Index, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import SeasonStatus
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farm, SeasonFarmland


class Season(SqlAlchemyBase):
    """
    Database Model for a farm's Season. A farm has at most one active and one planned season.
    """

    __tablename__ = "seasons"
    __table_args__ = (
        UniqueConstraint("farm_id", "number", name="uq_seasons_farm_id_number"),
        Index(
            "uq_seasons_farm_id_active",
            "farm_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "uq_seasons_farm_id_planned",
            "farm_id",
            unique=True,
            postgresql_where=text("status = 'planned'"),
            sqlite_where=text("status = 'planned'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False
    )
    farm: Mapped[Farm] = relationship("Farm", back_populates="seasons", lazy="raise")

    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[SeasonStatus] = mapped_column(
        Enum(SeasonStatus, native_enum=False), nullable=False, default=SeasonStatus.PLANNED
    )

    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    season_farmlands: Mapped[list[SeasonFarmland]] = relationship(
        "SeasonFarmland", back_populates="season", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Season {self.number} on Farm {self.farm_id} | Status: {self.status}>"
