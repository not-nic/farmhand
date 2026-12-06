"""task boards, crop pf targets, season farmland stage removal

Revision ID: d8a9adf76606
Revises: 3e1424b4a391
Create Date: 2026-12-05 20:51:50.439275

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd8a9adf76606'
down_revision: Union[str, None] = '3e1424b4a391'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Upgrade schema: add Precision Farming targets to 'crops', add task boards
    and columns, move tasks onto a board/column, and drop the 'stage' column
    from 'season_farmlands'.
    """
    # ### crops: Precision Farming nitrogen targets and yield potential ###
    op.add_column("crops", sa.Column("nitrogen_targets", sa.JSON(), nullable=True))
    op.add_column("crops", sa.Column("yield_potential", sa.JSON(), nullable=True))

    # ### task_boards: a column-based board of tasks for a farm ###
    op.create_table(
        "task_boards",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("GENERAL", "FIELDWORK", name="taskboardkind", native_enum=False),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ### task_columns: a column on a board that tasks are organised into ###
    op.create_table(
        "task_columns",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("board_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_done", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["board_id"], ["task_boards.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ### tasks: move onto a board/column with a position, drop 'completed' ###
    op.add_column("tasks", sa.Column("board_id", sa.UUID(), nullable=False))
    op.add_column("tasks", sa.Column("column_id", sa.UUID(), nullable=False))
    op.add_column(
        "tasks", sa.Column("position", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_foreign_key(
        "fk_tasks_board_id_task_boards",
        "tasks",
        "task_boards",
        ["board_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_tasks_column_id_task_columns", "tasks", "task_columns", ["column_id"], ["id"]
    )
    op.drop_column("tasks", "completed")

    # ### season_farmlands: drop 'stage' ###
    op.drop_column("season_farmlands", "stage")


def downgrade() -> None:
    """
    Downgrade schema: restore 'season_farmlands.stage', move tasks back to a
    plain 'completed' flag, and drop task boards/columns and the crops'
    Precision Farming targets.
    """
    # ### season_farmlands: restore 'stage' ###
    op.add_column(
        "season_farmlands",
        sa.Column(
            "stage",
            sa.Enum(
                "NOT_STARTED",
                "COVER_CROP",
                "SLURRY_MANURE",
                "CULTIVATED",
                "SOWN",
                "FERTILISED",
                "SPRAYED",
                "HARVESTED",
                name="seasonfarmlandstage",
                native_enum=False,
            ),
            nullable=False,
            server_default="not_started",
        ),
    )

    # ### tasks: restore 'completed', drop the board/column link ###
    op.add_column(
        "tasks", sa.Column("completed", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.drop_constraint("fk_tasks_column_id_task_columns", "tasks", type_="foreignkey")
    op.drop_constraint("fk_tasks_board_id_task_boards", "tasks", type_="foreignkey")
    op.drop_column("tasks", "position")
    op.drop_column("tasks", "column_id")
    op.drop_column("tasks", "board_id")

    # ### drop task_columns and task_boards ###
    op.drop_table("task_columns")
    op.drop_table("task_boards")

    # ### crops: drop Precision Farming targets ###
    op.drop_column("crops", "yield_potential")
    op.drop_column("crops", "nitrogen_targets")
