"""
Python Module containing the TaskColumn SQLAlchemy model.
"""

from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import UUID, Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.api.core.db.models._model_base import SqlAlchemyBase

if TYPE_CHECKING:
    from src.api.core.db.models import Task
    from src.api.core.db.models.tasks.task_board import TaskBoard


class TaskColumn(SqlAlchemyBase):
    """
    Database Model for a TaskColumn: a column on a TaskBoard that tasks are
    organised into.

    Attributes:
        id: the UUID of the column.
        board_id: the id of the board the column belongs to.
        name: the name of the column.
        position: the display order of the column amongst the board's columns.
        is_done: whether tasks in this column are considered complete.

    Required fields when creating a new column: board_id, name.
    """

    __tablename__ = "task_columns"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid4)

    board_id: Mapped[UUID] = mapped_column(
        UUID, ForeignKey("task_boards.id", ondelete="CASCADE"), nullable=False
    )
    board: Mapped[TaskBoard] = relationship("TaskBoard", back_populates="columns", lazy="raise")

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    tasks: Mapped[list[Task]] = relationship(
        "Task", back_populates="column", order_by="Task.position", lazy="raise"
    )

    def __repr__(self):
        return f"<TaskColumn: {self.name}, Board: {self.board_id}, Done: {self.is_done}>"
