"""
Python module containing a Crop database object.
"""

from typing import TYPE_CHECKING

from sqlalchemy import JSON, UUID, Boolean, Enum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import CropOrigin
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farm


class Crop(SqlAlchemyBase):
    """
    Database model for a Crop associated with a farm.

    Attributes:
        id: Auto-generated integer.
        farm_id: the id of the farm this crop belongs to.
        fruit_type: Key for the crop, e.g. 'WHEAT'.
        name: the display name, e.g. 'Wheat'.
        color: hex colour (e.g. '#a1b2c3') used by the UI.

        yield_per_ha: the yield per hectare.
        seed_liters_per_ha: the litres of seed required per hectare.
        price_per_liter: the base price per litre.
        nitrogen_per_kg_ha: the 'perfect' nitrogen per kg/ha for a crop.
        nitrogen_targets: Precision Farming target nitrogen (kg/ha) per soil type.
        yield_potential: Precision Farming yield potential multiplier per soil type.
        seed_rates: Precision Farming seed rates by level ("low", "medium", "high"), or None.
        root_crop: boolean if this is a root crop.
        needs_rolling: boolean if the crop needs rolling after sowing.
        cover_crop: boolean if this is a cover crop (never a main crop).
        planted_in: the months it can be planted in.
        harvested_in: the months it can be harvested in.

        origin: whether the crop came from the map or was created by the player.
        hidden: boolean if the farm has hidden this crop from its crop pickers.

    Required fields when creating a new crop: farm_id, fruit_type, name, origin,
    yield_per_ha, seed_liters_per_ha, root_crop, needs_rolling, planted_in, harvested_in.
    """

    __tablename__ = "crops"
    __table_args__ = (
        UniqueConstraint("farm_id", "fruit_type", name="uq_crops_farm_id_fruit_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    farm_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    farm: Mapped[Farm] = relationship("Farm", back_populates="crops")

    fruit_type: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    origin: Mapped[CropOrigin] = mapped_column(Enum(CropOrigin, native_enum=False), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)

    yield_per_ha: Mapped[float] = mapped_column(Float, nullable=False)
    seed_liters_per_ha: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_liter: Mapped[float | None] = mapped_column(Float, nullable=True)
    nitrogen_per_kg_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    nitrogen_targets: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    yield_potential: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    seed_rates: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    root_crop: Mapped[bool] = mapped_column(Boolean, nullable=False)
    needs_rolling: Mapped[bool] = mapped_column(Boolean, nullable=False)
    cover_crop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    planted_in: Mapped[list] = mapped_column(JSON, nullable=False)
    harvested_in: Mapped[list] = mapped_column(JSON, nullable=False)

    @property
    def sell_price_per_liter(self) -> float | None:
        """
        The price per litre with the farm's difficulty multiplier applied.
        """
        if self.price_per_liter is None:
            return None
        return self.price_per_liter * self.farm.difficulty.multiplier

    def __repr__(self):
        return f"<Crop: {self.fruit_type}>"
