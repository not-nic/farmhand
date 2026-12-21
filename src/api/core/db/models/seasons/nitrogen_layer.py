"""
Python module containing a NitrogenLayer database object.
"""

from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Enum, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase
from src.api.services.calculations.game_values import LayerRole, NitrogenSource

if TYPE_CHECKING:
    from src.api.core.db.models import SeasonFarmland


class NitrogenLayer(SqlAlchemyBase):
    """
    Database Model for one configured layer of a season farmland's
    nitrogen plan. Only organic layers store an amount; a top-up layer's
    amount is always the remainder, computed at read time.

    Attributes:
        id: the UUID of the layer.
        season_farmland_id: the id of the season farmland the layer belongs to.
        role: whether the layer is organic or a top-up.
        pass_number: the layer's order among the season farmland's stored layers.
        source: the nitrogen source the layer uses.
        kg_per_ha: the farmland-average rate, or None to use the default.
    """

    __tablename__ = "nitrogen_layers"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    season_farmland_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("season_farmlands.id", ondelete="CASCADE"), nullable=False
    )
    season_farmland: Mapped[SeasonFarmland] = relationship(
        "SeasonFarmland", back_populates="layers", lazy="raise"
    )

    role: Mapped[LayerRole] = mapped_column(Enum(LayerRole, native_enum=False), nullable=False)
    pass_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[NitrogenSource] = mapped_column(
        Enum(NitrogenSource, native_enum=False), nullable=False
    )
    kg_per_ha: Mapped[float | None] = mapped_column(Float, nullable=True)

    def __repr__(self):
        return (
            f"<NitrogenLayer {self.role} pass {self.pass_number} "
            f"on SeasonFarmland {self.season_farmland_id}>"
        )
