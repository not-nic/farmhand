from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Boolean, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Crop, Farmland, Season


class SeasonFarmland(SqlAlchemyBase):
    """
    Database Model for a SeasonFarmland, a 'card' on a season's board: one
    per farmland per season, holding its crop plan and work progress.
    """

    __tablename__ = "season_farmlands"
    __table_args__ = (
        UniqueConstraint("season_id", "farmland_id", name="uq_season_farmlands_season_farmland"),
    )

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    season_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )
    season: Mapped[Season] = relationship("Season", back_populates="season_farmlands")

    farmland_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("farmlands.id", ondelete="CASCADE"), nullable=False
    )
    farmland: Mapped[Farmland] = relationship("Farmland", back_populates="season_farmlands")

    crop_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("crops.id"), nullable=True)
    crop: Mapped[Crop | None] = relationship("Crop", foreign_keys=[crop_id])

    cover_crop_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("crops.id"), nullable=True)
    cover_crop: Mapped[Crop | None] = relationship("Crop", foreign_keys=[cover_crop_id])

    limed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    slurry: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    manure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    plowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_plowing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fallow: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    harvested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    def __repr__(self):
        return f"<SeasonFarmland Season: {self.season_id}, Farmland: {self.farmland_id}>"

    @property
    def empty(self) -> bool:
        """
        Check whether the card has no recorded progress, so it's safe to delete.

        :return: (bool) whether the card is empty
        """
        return not any(
            (
                self.crop_id,
                self.cover_crop_id,
                self.limed,
                self.slurry,
                self.manure,
                self.plowed,
                self.needs_plowing,
                self.fallow,
                self.notes,
                self.harvested_at,
            )
        )
