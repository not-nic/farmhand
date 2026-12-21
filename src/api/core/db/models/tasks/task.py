"""
Python Module containing the Task SQLAlchemy model.
"""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farm, Farmland, Season
    from src.api.core.db.models.tasks.task_board import TaskBoard
    from src.api.core.db.models.tasks.task_column import TaskColumn


class Task(SqlAlchemyBase):
    """
    Database Model for a Task.

    Attributes:
        id: The UUID of the Task.
        content: The content of the task
        created_at: The date and time the task was created
        farm: the Farm the task is attached too.
        board_id: the board the task belongs to.
        column_id: the column the task is currently in.
        position: the display order of the task within its column.
        farmland_id: an optional related farmland, cleared if it's deleted.
        season_id: an optional related season, cleared if it's deleted.

    Required attributes to create a task: content, farm_id, board_id, column_id, position.
    """

    __tablename__ = "tasks"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)
    content: Mapped[str] = mapped_column(String(280), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    farm_id: Mapped[UUID] = mapped_column(UUID, ForeignKey("farms.id"), nullable=False)
    farm: Mapped[Farm] = relationship("Farm", back_populates="tasks", lazy="raise")

    board_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("task_boards.id", ondelete="CASCADE"), nullable=False
    )
    board: Mapped[TaskBoard] = relationship("TaskBoard", back_populates="tasks", lazy="raise")

    column_id: Mapped[UUID] = mapped_column(UUID, ForeignKey("task_columns.id"), nullable=False)
    column: Mapped[TaskColumn] = relationship("TaskColumn", back_populates="tasks", lazy="selectin")

    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    farmland_id: Mapped[UUID | None] = mapped_column(
        UUID, ForeignKey("farmlands.id", ondelete="SET NULL"), nullable=True
    )
    farmland: Mapped[Farmland | None] = relationship("Farmland", lazy="raise")

    season_id: Mapped[UUID | None] = mapped_column(
        UUID, ForeignKey("seasons.id", ondelete="SET NULL"), nullable=True
    )
    season: Mapped[Season | None] = relationship("Season", lazy="raise")

    @property
    def completed(self) -> bool:
        """
        Whether the task is complete, derived from its column.
        :return: (bool) the column's 'is_done' value.
        """
        return bool(self.column and self.column.is_done)

    def __repr__(self):
        return f"Task(id={self.id}, content='{self.content}, farm_id={self.farm_id})"
