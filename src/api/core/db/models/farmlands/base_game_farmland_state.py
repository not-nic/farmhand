from typing import TYPE_CHECKING

from sqlalchemy import UUID, Boolean, Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import FertilizerStates
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farmland


class BaseGameFarmlandState(SqlAlchemyBase):
    """
    Database Model for a BaseGameFarmlandState, the base-game specific work
    state for a farmland.

    Attributes:
        id: the UUID of the farmland this state belongs to.
        fertilized: The fertilized state (0 - None, 50 - 50% fertilized, 100 - 100% fertilized)
        limed: boolean if the farmland is limed.
        farmland: The farmland this state is related too.

    Required fields when creating a new base game farmland state: fertilized, limed, farmland.
    """

    __tablename__ = "base_game_farmland_states"

    id: Mapped[UUID] = mapped_column(UUID, ForeignKey("farmlands.id"), primary_key=True)
    fertilized: Mapped[FertilizerStates] = mapped_column(
        Enum(FertilizerStates, native_enum=False),
        nullable=False,
        default=FertilizerStates.ZER0_PERCENT,
    )
    limed: Mapped[bool] = mapped_column(Boolean, nullable=True)
    farmland: Mapped[Farmland] = relationship("Farmland", back_populates="base_game_state")

    def __repr__(self):
        return (
            f"<BaseGameFarmlandState {self.farmland.number}, "
            f"Fertilized: {self.fertilized}, Limed: {self.limed}>"
        )
