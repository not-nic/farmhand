from sqlalchemy import JSON, Boolean, Double, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.api.core.db.models._model_base import SqlAlchemyBase


class Crop(SqlAlchemyBase):
    """
    Database Model for a Crop.

    Attributes:
        id: the auto-incremented integer.
        type: the type of crop e.g. wheat, barley etc.
        yield_per_ha: the yield per hectare.
        seeds_per_ha: the seeds required per hectare.
        nitrogen_per_kg_ha: The 'perfect' nitrogen per kg/ha for a crop.
        price: the base price of the crop (Hard difficulty).
        growth_stages: the stages of its growth.
        growth_duration: how long it takes to grow in months.
        root_crop: boolean if this is a root crop.
        planted_in: the months it can be planted in.
        harvested_in: the months it can be harvested in.
        nitrogen_targets: Precision Farming target nitrogen (kg/ha) per soil type.
        yield_potential: Precision Farming yield potential multiplier per soil type.

    Required fields when creating a new crop: All values.
    """

    __tablename__ = "crops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    yield_per_ha: Mapped[int] = mapped_column(Integer, nullable=False)
    seeds_per_ha: Mapped[int] = mapped_column(Integer, nullable=False)
    nitrogen_per_kg_ha: Mapped[int] = mapped_column(Integer, nullable=True)
    price: Mapped[float] = mapped_column(Double, nullable=False)
    growth_stages: Mapped[int] = mapped_column(Integer, nullable=False)
    growth_duration: Mapped[int] = mapped_column(Integer, nullable=False)
    root_crop: Mapped[bool] = mapped_column(Boolean, nullable=False)
    planted_in: Mapped[str] = mapped_column(String(255), nullable=False)
    harvested_in: Mapped[str] = mapped_column(String(255), nullable=False)
    nitrogen_targets: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    yield_potential: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    def __repr__(self):
        return f"<Crop: {self.type}>"
