"""
Python module containing a SeasonFarmlandEvent database object.
"""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, UUID, DateTime, Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import FieldEventKind
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import SeasonFarmland


class SeasonFarmlandEvent(SqlAlchemyBase):
    """
    Database Model for a season 'event' for each owned farmland, like marking a field
    as plowed, limed, or fertilised.

    Attributes:
        id: the UUID of the event.
        season_farmland_id: the id of the season farmland the event belongs to.
        kind: the kind of event.
        payload: event-specific data, e.g. a nitrogen application snapshot.
        created_at: when the event was recorded.
    """

    __tablename__ = "season_farmland_events"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    season_farmland_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("season_farmlands.id", ondelete="CASCADE"), nullable=False
    )
    season_farmland: Mapped[SeasonFarmland] = relationship(
        "SeasonFarmland", back_populates="events", lazy="raise"
    )

    kind: Mapped[FieldEventKind] = mapped_column(
        Enum(FieldEventKind, native_enum=False), nullable=False
    )
    payload: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    def __repr__(self):
        return f"<SeasonFarmlandEvent {self.kind} on SeasonFarmland {self.season_farmland_id}>"
