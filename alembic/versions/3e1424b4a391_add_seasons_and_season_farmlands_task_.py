"""add seasons and season farmlands, task fks

Revision ID: 3e1424b4a391
Revises: 0dd18ae48769
Create Date: 2026-12-05 16:24:32.197840

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3e1424b4a391'
down_revision: Union[str, None] = '0dd18ae48769'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Upgrade schema: add 'seasons' and 'season_farmlands', and link 'tasks' to
    an optional farmland and season.
    """
    # ### seasons: a farm-level 'year', at most one active and one planned per farm ###
    op.create_table(
        "seasons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PLANNED", "ACTIVE", "COMPLETED", name="seasonstatus", native_enum=False),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("farm_id", "number", name="uq_seasons_farm_id_number"),
    )
    op.create_index(
        "uq_seasons_farm_id_active",
        "seasons",
        ["farm_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "uq_seasons_farm_id_planned",
        "seasons",
        ["farm_id"],
        unique=True,
        postgresql_where=sa.text("status = 'planned'"),
        sqlite_where=sa.text("status = 'planned'"),
    )

    # ### season_farmlands: one 'card' per farmland per season ###
    op.create_table(
        "season_farmlands",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("season_id", sa.UUID(), nullable=False),
        sa.Column("farmland_id", sa.UUID(), nullable=False),
        sa.Column("crop_id", sa.Integer(), nullable=True),
        sa.Column("cover_crop", sa.String(length=100), nullable=True),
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
        ),
        sa.Column("limed", sa.Boolean(), nullable=False),
        sa.Column("slurry", sa.Boolean(), nullable=False),
        sa.Column("manure", sa.Boolean(), nullable=False),
        sa.Column("plowed", sa.Boolean(), nullable=False),
        sa.Column("needs_plowing", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("harvested_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["farmland_id"], ["farmlands.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["crop_id"], ["crops.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "season_id", "farmland_id", name="uq_season_farmlands_season_farmland"
        ),
    )

    # ### tasks: optional links to a farmland and/or season, cleared on delete ###
    op.add_column("tasks", sa.Column("farmland_id", sa.UUID(), nullable=True))
    op.add_column("tasks", sa.Column("season_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_tasks_farmland_id_farmlands",
        "tasks",
        "farmlands",
        ["farmland_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_tasks_season_id_seasons",
        "tasks",
        "seasons",
        ["season_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """
    Downgrade schema: drop the task farmland/season links and the
    season_farmlands / seasons tables.
    """
    # ### tasks: drop the farmland/season links ###
    op.drop_constraint("fk_tasks_season_id_seasons", "tasks", type_="foreignkey")
    op.drop_constraint("fk_tasks_farmland_id_farmlands", "tasks", type_="foreignkey")
    op.drop_column("tasks", "season_id")
    op.drop_column("tasks", "farmland_id")

    # ### drop season_farmlands and seasons ###
    op.drop_table("season_farmlands")
    op.drop_index("uq_seasons_farm_id_planned", table_name="seasons")
    op.drop_index("uq_seasons_farm_id_active", table_name="seasons")
    op.drop_table("seasons")
