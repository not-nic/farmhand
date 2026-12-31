"""
Python module containing a NitrogenPass database object.
"""

from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Boolean, Enum, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import NitrogenSource, NitrogenTiming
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
        timing: when the pass is spread, at sowing or while the crop is growing.
        allocated: if the pass was made by the Plan fertiliser dialog.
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
    timing: Mapped[NitrogenTiming] = mapped_column(
        Enum(NitrogenTiming, native_enum=False), nullable=False, default=NitrogenTiming.SOWING
    )
    allocated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    def __repr__(self):
        return f"<NitrogenPass {self.pass_number} on SeasonFarmland {self.season_farmland_id}>"
