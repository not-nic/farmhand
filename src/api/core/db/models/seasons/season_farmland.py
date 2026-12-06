from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import SeasonFarmlandStage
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
    crop: Mapped[Crop | None] = relationship("Crop")

    cover_crop: Mapped[str | None] = mapped_column(String(100), nullable=True)

    stage: Mapped[SeasonFarmlandStage] = mapped_column(
        Enum(SeasonFarmlandStage, native_enum=False),
        nullable=False,
        default=SeasonFarmlandStage.NOT_STARTED,
    )

    limed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    slurry: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    manure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    plowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_plowing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    harvested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    @validates("stage")
    def _validate_stage(self, key, value: SeasonFarmlandStage) -> SeasonFarmlandStage:
        """
        Keep 'harvested_at' in sync with 'stage'.
        :param key: the attribute name being set.
        :param value: the new stage value.
        :return: the (unchanged) stage value.
        """
        if value == SeasonFarmlandStage.HARVESTED:
            if self.harvested_at is None:
                self.harvested_at = datetime.now()
        else:
            self.harvested_at = None
        return value

    def __repr__(self):
        return (
            f"<SeasonFarmland Season: {self.season_id}, Farmland: {self.farmland_id}, "
            f"Stage: {self.stage}>"
        )
