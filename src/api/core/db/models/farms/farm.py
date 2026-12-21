from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import Difficulty, FarmTypes
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Crop, Farmland, Season, Task, TaskBoard, User


class Farm(SqlAlchemyBase):
    """
    Database Model for a User's Farm.

    Attributes:
        id: the UUID of the Farm.
        name: the user-supplied name of the farm.
        description: the long description of the farm
        map_name: the name of the map they are playing on.
        map_id: the id of the map they are playing on (if scraped).
        map_category: the category of the map, e.g. 'European Maps'.
        map_width: the width of the map in metres.
        map_height: the height of the map in metres.
        map_overview_uri: the s3:// uri of the map's overview image.
        map_icon_uri: the s3:// uri of the map's icon image.
        created_at: timestamp the farm was created.
        owner_id: the user who owns the farm.
        farm_type: type of farm which defines which farmlands can be created (Base Game vs Precision Farming).

    Required fields when creating a new farm: name, map_name and owner_id.
    """

    __tablename__ = "farms"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    map_name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    owner_id: Mapped[UUID] = mapped_column(UUID, ForeignKey("users.id"), nullable=False)
    map_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    map_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    map_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    map_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    map_overview_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    map_icon_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)

    farm_type: Mapped[FarmTypes] = mapped_column(
        Enum(FarmTypes, native_enum=False), nullable=False, default=FarmTypes.BASE
    )

    difficulty: Mapped[Difficulty] = mapped_column(
        Enum(Difficulty, native_enum=False), nullable=False, default=Difficulty.MEDIUM
    )

    user: Mapped[User] = relationship("User", back_populates="farms", lazy="raise")

    farmlands: Mapped[list[Farmland]] = relationship(
        "Farmland", back_populates="farm", cascade="all, delete-orphan"
    )

    tasks: Mapped[list[Task]] = relationship(
        "Task", back_populates="farm", cascade="all, delete-orphan"
    )

    seasons: Mapped[list[Season]] = relationship(
        "Season", back_populates="farm", cascade="all, delete-orphan", lazy="selectin"
    )

    boards: Mapped[list[TaskBoard]] = relationship(
        "TaskBoard", back_populates="farm", cascade="all, delete-orphan"
    )

    crops: Mapped[list[Crop]] = relationship(
        "Crop", back_populates="farm", cascade="all, delete-orphan", order_by="Crop.name"
    )

    def __repr__(self):
        return f"<Farm: {self.name}, Map: {self.map_name}>"

    @property
    def active_season(self) -> Season | None:
        """
        Get the farm's current (active) season, if one exists.
        :return: (Season) the active season, or None.
        """
        return next((season for season in self.seasons if season.status == "active"), None)

    @property
    def planned_season(self) -> Season | None:
        """
        Get the farm's planned ('next year') season, if one exists.
        :return: (Season) the planned season, or None.
        """
        return next((season for season in self.seasons if season.status == "planned"), None)
