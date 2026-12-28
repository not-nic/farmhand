from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID as PyUUID
from uuid import uuid4

from sqlalchemy import JSON, UUID, Boolean, DateTime, Enum, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import CropStatus, FieldEventKind
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Crop, Farmland, NitrogenLayer, Season, SeasonFarmlandEvent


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
    season: Mapped[Season] = relationship(
        "Season", back_populates="season_farmlands", lazy="selectin"
    )

    farmland_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("farmlands.id", ondelete="CASCADE"), nullable=False
    )
    farmland: Mapped[Farmland] = relationship(
        "Farmland", back_populates="season_farmlands", lazy="selectin"
    )

    crop_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("crops.id"), nullable=True)
    crop: Mapped[Crop | None] = relationship("Crop", foreign_keys=[crop_id], lazy="selectin")

    cover_crop_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("crops.id"), nullable=True
    )
    cover_crop: Mapped[Crop | None] = relationship(
        "Crop", foreign_keys=[cover_crop_id], lazy="selectin"
    )

    chopped_straw: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fallow: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    crop_status: Mapped[CropStatus] = mapped_column(
        Enum(CropStatus, native_enum=False), nullable=False, default=CropStatus.GROWING
    )
    harvested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ph: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    events: Mapped[list[SeasonFarmlandEvent]] = relationship(
        "SeasonFarmlandEvent",
        back_populates="season_farmland",
        cascade="all, delete-orphan",
        order_by="SeasonFarmlandEvent.created_at",
        lazy="selectin",
    )
    layers: Mapped[list[NitrogenLayer]] = relationship(
        "NitrogenLayer",
        back_populates="season_farmland",
        cascade="all, delete-orphan",
        order_by="NitrogenLayer.pass_number",
        lazy="selectin",
    )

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
                self.chopped_straw,
                self.fallow,
                self.notes,
                self.ph,
                self.harvested_at,
                self.events,
                self.layers,
            )
        )

    @property
    def finished(self) -> bool:
        """
        Check whether the card's crop is done with: harvested, fallow or no crop.

        :return: (bool) whether the card is finished.
        """
        return self.crop_status == CropStatus.HARVESTED or self.fallow or self.crop_id is None

    @property
    def has_root_crop(self) -> bool:
        """
        Check whether the card's crop is a root crop.

        :return: (bool) whether the crop is set and is a root crop.
        """
        return self.crop is not None and self.crop.root_crop

    @property
    def applied_nitrogen_events(self) -> dict[PyUUID, SeasonFarmlandEvent]:
        """
        Map each applied nitrogen layer's id to the event that applied it.

        :return: (dict[PyUUID, SeasonFarmlandEvent]) applied layer id to event.
        """
        mapping = {}
        for event in self.events:
            if event.kind == FieldEventKind.NITROGEN_APPLIED and event.payload:
                mapping[PyUUID(event.payload["layer_id"])] = event
        return mapping

    @property
    def limed_this_season(self) -> bool:
        """
        Check whether a lime event has been recorded this season.

        :return: (bool) whether any recorded event is a 'limed' event.
        """
        return any(event.kind == FieldEventKind.LIMED for event in self.events)
