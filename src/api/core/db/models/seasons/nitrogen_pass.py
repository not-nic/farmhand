"""
Python module containing a NitrogenPass database object.
"""

from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Enum, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import NitrogenSource
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import SeasonFarmland


class NitrogenPass(SqlAlchemyBase):
    """
    Database Model for one pass of a season farmland's nitrogen plan: a source
    spread at a rate, or at whatever the crop still needs when it has no rate.

    Attributes:
        id: the UUID of the pass.
        season_farmland_id: the id of the season farmland the pass belongs to.
        pass_number: the pass's position in the plan, from 1.
        source: the nitrogen source the pass spreads.
        kg_per_ha: the rate on the main soil type, or None for the default or the rest.
    """

    __tablename__ = "nitrogen_passes"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    season_farmland_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("season_farmlands.id", ondelete="CASCADE"), nullable=False
    )
    season_farmland: Mapped[SeasonFarmland] = relationship(
        "SeasonFarmland", back_populates="passes", lazy="raise"
    )

    pass_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[NitrogenSource] = mapped_column(
        Enum(NitrogenSource, native_enum=False), nullable=False
    )
    kg_per_ha: Mapped[float | None] = mapped_column(Float, nullable=True)

    def __repr__(self):
        return f"<NitrogenPass {self.pass_number} on SeasonFarmland {self.season_farmland_id}>"
