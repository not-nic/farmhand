from typing import TYPE_CHECKING

from sqlalchemy import UUID, Double, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farmland


class PrecisionFarmlandState(SqlAlchemyBase):
    """
    Database Model for the precision-farming specific work state for a farmland.

    Attributes:
        id: the UUID of the farmland this state belongs to.
        nitrogen_level: The nitrogen level of the farmland in kg/ha.
        ph_level: the pH level of the farmland.
        farmland: The farmland this state is related too.

    Required fields when creating a new precision farmland state: nitrogen_level, ph_level, farmland.
    """

    __tablename__ = "precision_farmland_states"

    id: Mapped[UUID] = mapped_column(UUID, ForeignKey("farmlands.id"), primary_key=True)
    nitrogen_level: Mapped[int] = mapped_column(Integer, nullable=True)
    ph_level: Mapped[float] = mapped_column(Double, nullable=True)

    farmland: Mapped[Farmland] = relationship("Farmland", back_populates="precision_state")

    def __repr__(self):
        return (
            f"<PrecisionFarmlandState {self.farmland.number}, "
            f"Nitrogen: {self.nitrogen_level}, pH: {self.ph_level}>"
        )
