from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, UUID, Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from src.api.constants import FarmlandType, FarmTypes, SeasonStatus, SoilTypes
from src.api.core.db.models._model_base import SqlAlchemyBase
from src.api.core.schema.precision_farming import SoilComposition

if TYPE_CHECKING:
    from src.api.core.db.models import BaseGameFarmlandState, Farm, SeasonFarmland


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
        soil_zones: polygons of each soil type within the farmland, in map metres.
        type: how the farmland is marked, e.g. a field, yard or meadow.
        organic: whether the farmland is marked as organic, limiting its
            nitrogen plan to organic sources.
        created_at: Timestamp of when the farmland was created.
        combined_into_id: the id of the main farmland this farmland is a member of, if any.

    Required fields when creating a new farmland: farm_id, number.
    """

    __tablename__ = "farmlands"
    __table_args__ = (UniqueConstraint("farm_id", "number", name="uq_farmlands_farm_id_number"),)

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)
    farm_id: Mapped[UUID] = mapped_column(UUID, ForeignKey("farms.id"), nullable=False)
    farm: Mapped[Farm] = relationship("Farm", back_populates="farmlands", lazy="selectin")

    number: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    size_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    price_per_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    price_scale: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, default=1)

    starting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    coordinates: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    soil_types: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    soil_zones: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    type: Mapped[FarmlandType] = mapped_column(
        Enum(FarmlandType, native_enum=False), nullable=False, default=FarmlandType.FIELD
    )
    organic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    combined_into_id: Mapped[UUID | None] = mapped_column(
        UUID, ForeignKey("farmlands.id", ondelete="SET NULL"), nullable=True
    )
    combined_into: Mapped[Farmland | None] = relationship(
        "Farmland",
        remote_side=[id],
        back_populates="members",
        foreign_keys=[combined_into_id],
        lazy="selectin",
    )
    members: Mapped[list[Farmland]] = relationship(
        "Farmland",
        back_populates="combined_into",
        foreign_keys=[combined_into_id],
        lazy="selectin",
        join_depth=2,
    )

    base_game_state: Mapped[BaseGameFarmlandState] = relationship(
        "BaseGameFarmlandState",
        back_populates="farmland",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    seasons: Mapped[list[SeasonFarmland]] = relationship(
        "SeasonFarmland",
        back_populates="farmland",
        cascade="all, delete-orphan",
        lazy="selectin",
        join_depth=2,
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
    def field_size_ha(self) -> float:
        """
        This farmland's size plus its combined members' sizes.
        :return: (float) the combined field's size in hectares.
        """
        total = float(self.size_ha or 0)
        total += sum(float(member.size_ha or 0) for member in self.members)
        return total

    @property
    def field_soil_types(self) -> dict[str, float] | None:
        """
        The soil type split across this farmland and its combined members,
        weighted by each one's area. Members (or this farmland) with no soil
        data are ignored.
        :return: (dict) the area-weighted soil split, or None if none of the
        group has soil data.
        """
        weighted_totals: dict[str, float] = {}
        total_area = 0.0

        for farmland in [self, *self.members]:
            if not farmland.soil_types:
                continue

            area = float(farmland.size_ha or 0)
            for soil_type, percent in farmland.soil_types.items():
                weighted_totals[soil_type] = weighted_totals.get(soil_type, 0.0) + (percent * area)
            total_area += area

        if total_area == 0:
            return None

        return {soil_type: value / total_area for soil_type, value in weighted_totals.items()}

    @property
    def soil_composition(self) -> SoilComposition:
        """
        The share of each known soil type on this farmland and its combined members.
        :return: (SoilComposition) the soil composition, with no soil types when there is no soil data.
        """
        percentages = {
            soil_type: percent
            for soil_type, percent in (self.field_soil_types or {}).items()
            if soil_type in SoilTypes
        }
        return SoilComposition(field_size_ha=self.field_size_ha, **percentages)

    @property
    def field_soil_zones(self) -> dict[str, list] | None:
        """
        The soil type polygons of this farmland and its combined members, merged per soil type.
        :return: (dict[str, list] | None) the merged polygons, or None if none of the group has soil zones.
        """
        merged: dict[str, list] = {}

        for farmland in [self, *self.members]:
            for soil_type, polygons in (farmland.soil_zones or {}).items():
                merged.setdefault(soil_type, []).extend(polygons)

        return merged or None

    @property
    def can_join_combined_field(self) -> bool:
        """
        Check if this farmland can join a combined field.
        A farmland can join when it's owned, isn't already a member of a
        combined field, and isn't itself a main farmland with members.
        :return: (bool) if the farmland can join a combined field.
        """
        return all((self.owned, not self.is_combined_member, not self.members))

    @property
    def is_combined_member(self) -> bool:
        """
        Check if this farmland is a member of another farmland's combined field.
        :return: (bool) if the farmland is combined into a main farmland.
        """
        return self.combined_into_id is not None

    @property
    def is_precision_farming(self) -> bool:
        """
        Check if this farmland belongs to a Precision Farming farm.
        :return: (bool) if the farm is a Precision Farming farm.
        """
        return self.farm.farm_type == FarmTypes.PRECISION_FARMING

    @property
    def is_field(self) -> bool:
        """
        Check if this farmland is marked as a field, so it's included in the season plan.
        :return: (bool) if the farmland is a field.
        """
        return self.type == FarmlandType.FIELD

    @property
    def active_season(self) -> SeasonFarmland | None:
        """
        Get this farmland's season in the farm's active season.
        :return: (SeasonFarmland | None) the active season, None if the farmland isn't in it.
        """
        return next(
            (season for season in self.seasons if season.season.status == SeasonStatus.ACTIVE), None
        )

    def get_season(self, number: int) -> SeasonFarmland | None:
        """
        Get this farmland's season with a number.
        :param number: (int) the season's number.
        :return: (SeasonFarmland | None) the season, None if the farmland isn't in it.
        """
        return next((season for season in self.seasons if season.number == number), None)
