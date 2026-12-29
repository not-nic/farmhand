from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID as PyUUID
from uuid import uuid4

from sqlalchemy import JSON, UUID, Boolean, DateTime, Enum, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import CropStatus, FieldEventKind, SeasonStatus
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Crop, Farmland, NitrogenPass, Season, SeasonFarmlandEvent


class SeasonFarmland(SqlAlchemyBase):
    """
    Database Model for a farmland's season, holding its crop plan and work progress.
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
        "Farmland", back_populates="seasons", lazy="selectin", join_depth=2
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
    passes: Mapped[list[NitrogenPass]] = relationship(
        "NitrogenPass",
        back_populates="season_farmland",
        cascade="all, delete-orphan",
        order_by="NitrogenPass.pass_number",
        lazy="selectin",
    )

    def __repr__(self):
        return f"<SeasonFarmland Season: {self.season_id}, Farmland: {self.farmland_id}>"

    @property
    def empty(self) -> bool:
        """
        Check whether the farmland season has no recorded progress, so it's safe to delete.

        :return: (bool) whether the farmland season is empty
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
                self.passes,
            )
        )

    @property
    def finished(self) -> bool:
        """
        Check whether the farmland season's crop is done with: harvested, fallow or no crop.

        :return: (bool) whether the farmland season is finished.
        """
        return self.crop_status == CropStatus.HARVESTED or self.fallow or self.crop_id is None

    @property
    def has_root_crop(self) -> bool:
        """
        Check whether the farmland season's crop is a root crop.

        :return: (bool) whether the crop is set and is a root crop.
        """
        return self.crop is not None and self.crop.root_crop

    @property
    def applied_nitrogen_events(self) -> dict[PyUUID, SeasonFarmlandEvent]:
        """
        Map each applied nitrogen pass's id to the event that applied it.

        :return: (dict[PyUUID, SeasonFarmlandEvent]) applied pass id to event.
        """
        mapping = {}
        for event in self.events:
            if event.kind == FieldEventKind.NITROGEN_APPLIED and event.payload:
                # The stored key keeps its old name so earlier events still load.
                mapping[PyUUID(event.payload["layer_id"])] = event
        return mapping

    @property
    def number(self) -> int:
        """
        Get the number of the season this belongs to.
        :return: (int) the season's number.
        """
        return self.season.number

    @property
    def is_cropped(self) -> bool:
        """
        Check whether the season has a crop and isn't fallow, so it's harvested.
        :return: (bool) whether the season is cropped.
        """
        return self.crop is not None and not self.fallow

    @property
    def area_ha(self) -> float:
        """
        Get the area farmed this season, including the farmland's combined members.
        :return: (float) the area in hectares.
        """
        return self.farmland.field_size_ha

    @property
    def crop_type(self) -> str | None:
        """
        Get the fruit type of the season's crop.
        :return: (str | None) the crop's fruit type, None with no crop.
        """
        return self.crop.fruit_type if self.crop else None

    @property
    def cover_crop_type(self) -> str | None:
        """
        Get the fruit type of the season's cover crop.
        :return: (str | None) the cover crop's fruit type, None with no cover crop.
        """
        return self.cover_crop.fruit_type if self.cover_crop else None

    @property
    def limed_this_season(self) -> bool:
        """
        Check whether a lime event has been recorded this season.

        :return: (bool) whether any recorded event is a 'limed' event.
        """
        return self.get_event(FieldEventKind.LIMED) is not None

    @property
    def last_limed(self) -> int | None:
        """
        Get the latest earlier season the farmland was limed in.
        :return: (int | None) that season's number, None if it was never limed before this season.
        """
        return max(
            (
                season.number
                for season in self.farmland.seasons
                if season.number < self.number and season.limed_this_season
            ),
            default=None,
        )

    @property
    def previous(self) -> SeasonFarmland | None:
        """
        Get the farmland's season just before this one.
        :return: (SeasonFarmland | None) the season numbered one lower, None if there isn't one.
        """
        return next(
            (season for season in self.farmland.seasons if season.number == self.number - 1), None
        )

    @property
    def can_record(self) -> bool:
        """
        Check whether work can be recorded this season.
        :return: (bool) True in an active season, or a planned one once the previous season's crop is finished.
        """
        if self.season.status == SeasonStatus.PLANNED:
            previous = self.previous
            return previous is None or previous.finished
        return self.season.status == SeasonStatus.ACTIVE

    def get_event(self, kind: FieldEventKind) -> SeasonFarmlandEvent | None:
        """
        Get the event of a kind recorded this season.
        :param kind: (FieldEventKind) the kind of event.
        :return: (SeasonFarmlandEvent | None) the event, None if it isn't recorded.
        """
        return next((event for event in self.events if event.kind == kind), None)
