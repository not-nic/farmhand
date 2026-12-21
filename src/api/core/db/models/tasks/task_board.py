"""
Python Module containing the TaskBoard SQLAlchemy model.
"""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.constants import TaskBoardKind
from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Farm, Task
    from src.api.core.db.models.tasks.task_column import TaskColumn


class TaskBoard(SqlAlchemyBase):
    """
    Database Model for a TaskBoard: a column-based board of tasks for a farm.

    Attributes:
        id: the UUID of the board.
        farm_id: the id of the farm the board belongs to.
        name: the name of the board.
        kind: the kind of board, 'general' or 'fieldwork'.
        position: the display order of the board amongst the farm's boards.
        created_at: the date and time the board was created.

    Required fields when creating a new board: farm_id, name, kind.
    """

    __tablename__ = "task_boards"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    farm_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False
    )
    farm: Mapped[Farm] = relationship("Farm", back_populates="boards", lazy="raise")

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[TaskBoardKind] = mapped_column(Enum(TaskBoardKind, native_enum=False))
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    columns: Mapped[list[TaskColumn]] = relationship(
        "TaskColumn",
        back_populates="board",
        cascade="all, delete-orphan",
        order_by="TaskColumn.position",
        lazy="selectin",
    )

    tasks: Mapped[list[Task]] = relationship(
        "Task", back_populates="board", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<TaskBoard: {self.name} ({self.kind}), Farm: {self.farm_id}>"
