from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, UUID, Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import WeedStates
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import (
        BaseGameFarmlandState,
        Farm,
        PrecisionFarmlandState,
        SeasonFarmland,
    )

# Minimum percentage of a farmland's area that must be classified as "farmland"
# (as opposed to city, forest, water etc.) for it to be considered farmable.
# Mirrors the rule used by the map-viewer (see FarmlandOverview.vue).
FARMLAND_THRESHOLD = 95


class Farmland(SqlAlchemyBase):
    """
    Database Model for a Farmland, taken from an ingested map in the data-api.

    Attributes:
        id: the UUID of the farmland.
        farm_id: the id of the farm the farmland belongs to.
        number: the in-game farmland number, unique per farm.
        name: an optional user-supplied label e.g. 'Top Fields'.
        size_ha: the size of the farmland in hectares.
        price_per_ha: the price of the farmland per hectare.
        price_scale: the price multiplier for the farmland.
        starting: whether the farmland is owned at the start of a new save.
        owned: whether the current player owns this farmland.
        coordinates: polygon data, in map metres.
        soil_types: percentage of the farmland covered by each soil type.
        area_types: percentage of the farmland covered by each area type.
        plowed: boolean if the farmland is plowed.
        rolled: boolean if the farmland is rolled.
        mulched: boolean if the farmland is mulched.
        weeds: Value of the type of weeds in the farmland:
            (0 - None, 1 - Small, 2 - Medium, 3 - Large, 4 - Sprayed)
        created_at: Timestamp of when the farmland was created.

    Required fields when creating a new farmland: farm_id, number.
    """

    __tablename__ = "farmlands"
    __table_args__ = (UniqueConstraint("farm_id", "number", name="uq_farmlands_farm_id_number"),)

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(UUID, ForeignKey("farms.id"), nullable=False)
    farm: Mapped[Farm] = relationship("Farm", back_populates="farmlands")

    number: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    size_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    price_per_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    price_scale: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, default=1)

    starting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    coordinates: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    soil_types: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    area_types: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    plowed: Mapped[bool] = mapped_column(Boolean, nullable=True, default=True)
    rolled: Mapped[bool] = mapped_column(Boolean, nullable=True, default=True)
    mulched: Mapped[bool] = mapped_column(Boolean, nullable=True, default=True)

    weeds: Mapped[WeedStates] = mapped_column(
        Enum(WeedStates, native_enum=False), nullable=True, default=WeedStates.NO_WEEDS
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    base_game_state: Mapped[BaseGameFarmlandState] = relationship(
        "BaseGameFarmlandState",
        back_populates="farmland",
        uselist=False,
        cascade="all, delete-orphan",
    )

    precision_state: Mapped[PrecisionFarmlandState] = relationship(
        "PrecisionFarmlandState",
        back_populates="farmland",
        uselist=False,
        cascade="all, delete-orphan",
    )

    season_farmlands: Mapped[list[SeasonFarmland]] = relationship(
        "SeasonFarmland", back_populates="farmland", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Farmland {self.number} in Farm {self.farm_id} | Owned: {self.owned}>"

    @property
    def price(self) -> float | None:
        """
        The total price to purchase this farmland: size_ha * price_per_ha * price_scale.
        :return: (float) the total price, or None if any of the pricing fields are missing.
        """
        if self.size_ha is None or self.price_per_ha is None:
            return None
        scale = self.price_scale if self.price_scale is not None else 1
        return float(self.size_ha) * float(self.price_per_ha) * float(scale)

    @property
    def is_farmable(self) -> bool:
        """
        Whether this farmland is considered farmable, using the 'area-types' value
        from the data-api, and if the farmland area is over 95%.
        :return: (bool) if the farmland is farmable.
        """
        if self.starting:
            return True

        if not self.area_types:
            return False

        farmland_percent = next(
            (value for key, value in self.area_types.items() if key.lower() == "farmland"), 0
        )
        return farmland_percent >= FARMLAND_THRESHOLD
