"""seasons planning

Adds 'farmlands.organic', 'season_farmlands.chopped_straw', 'season_farmlands.crop_status',
and the 'season_farmland_events' and 'nitrogen_layers' tables, replacing the
'limed', 'slurry', 'manure', 'plowed' and 'needs_plowing' toggles on
'season_farmlands' with recorded events. Drops the unused
'precision_farmland_states' table, 'crops.nitrogen_per_kg_ha' (nitrogen
targets now come from 'crops.nitrogen_targets', per soil type), and the
'farmlands.plowed', 'rolled', 'mulched' and 'weeds' work state (field work
now lives in a season's flag chips, backed by recorded events).

Revision ID: a5aa81dcccf4
Revises: 79f946ad2c0f
Create Date: 2026-12-15 15:44:23.819336

"""
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a5aa81dcccf4'
down_revision: Union[str, None] = '79f946ad2c0f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Upgrade schema: add 'farmlands.organic' and 'season_farmlands.chopped_straw',
    create 'season_farmland_events' and 'nitrogen_layers', backfill plowed/limed
    events for existing season farmlands, drop the old toggle columns, and drop the unused
    'precision_farmland_states' table, 'crops.nitrogen_per_kg_ha' and the
    'farmlands' work state columns.
    """
    op.add_column(
        "farmlands",
        sa.Column("organic", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column("chopped_straw", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column(
            "crop_status",
            sa.Enum("GROWING", "READY", "HARVESTED", name="cropstatus", native_enum=False),
            nullable=False,
            server_default="GROWING",
        ),
    )

    op.create_table(
        "season_farmland_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("season_farmland_id", sa.UUID(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "PLOWED",
                "SOWN",
                "ROLLED",
                "LIMED",
                "SPRAYED",
                "WEEDED",
                "NITROGEN_APPLIED",
                name="fieldeventkind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["season_farmland_id"], ["season_farmlands.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "nitrogen_layers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("season_farmland_id", sa.UUID(), nullable=False),
        sa.Column(
            "role", sa.Enum("ORGANIC", "TOP_UP", name="layerrole", native_enum=False), nullable=False
        ),
        sa.Column("pass_number", sa.Integer(), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "SLURRY",
                "MANURE",
                "DIGESTATE",
                "LIQUID_FERTILIZER",
                "SOLID_FERTILIZER",
                name="nitrogensource",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("kg_per_ha", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["season_farmland_id"], ["season_farmlands.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # ### backfill plowed/limed events for season farmlands that already recorded them ###
    bind = op.get_bind()
    season_farmlands_table = sa.table(
        "season_farmlands",
        sa.column("id", sa.UUID()),
        sa.column("created_at", sa.DateTime()),
        sa.column("plowed", sa.Boolean()),
        sa.column("limed", sa.Boolean()),
    )
    events_table = sa.table(
        "season_farmland_events",
        sa.column("id", sa.UUID()),
        sa.column("season_farmland_id", sa.UUID()),
        sa.column("kind", sa.String()),
        sa.column("payload", sa.JSON()),
        sa.column("created_at", sa.DateTime()),
    )

    season_farmlands = bind.execute(
        sa.select(
            season_farmlands_table.c.id,
            season_farmlands_table.c.created_at,
            season_farmlands_table.c.plowed,
            season_farmlands_table.c.limed,
        )
    ).fetchall()

    events_to_insert = [
        {
            "id": uuid4(),
            "season_farmland_id": season_farmland.id,
            "kind": kind,
            "payload": None,
            "created_at": season_farmland.created_at,
        }
        for season_farmland in season_farmlands
        for kind, done in (
            ("PLOWED", season_farmland.plowed),
            ("LIMED", season_farmland.limed),
        )
        if done
    ]

    if events_to_insert:
        bind.execute(events_table.insert(), events_to_insert)

    op.drop_column("season_farmlands", "limed")
    op.drop_column("season_farmlands", "slurry")
    op.drop_column("season_farmlands", "manure")
    op.drop_column("season_farmlands", "plowed")
    op.drop_column("season_farmlands", "needs_plowing")

    op.drop_table("precision_farmland_states")

    op.drop_column("crops", "nitrogen_per_kg_ha")

    op.drop_column("farmlands", "plowed")
    op.drop_column("farmlands", "rolled")
    op.drop_column("farmlands", "mulched")
    op.drop_column("farmlands", "weeds")


def downgrade() -> None:
    """
    Downgrade schema: re-add the 'farmlands' work state columns and
    'crops.nitrogen_per_kg_ha' (empty), recreate 'precision_farmland_states'
    (empty), restore the old toggle columns (backfilled from recorded
    events), then drop 'nitrogen_layers', 'season_farmland_events' and the
    new columns.
    """
    op.add_column("farmlands", sa.Column("plowed", sa.Boolean(), nullable=True))
    op.add_column("farmlands", sa.Column("rolled", sa.Boolean(), nullable=True))
    op.add_column("farmlands", sa.Column("mulched", sa.Boolean(), nullable=True))
    op.add_column(
        "farmlands",
        sa.Column(
            "weeds",
            sa.Enum(
                "NO_WEEDS",
                "SMALL_WEEDS",
                "MEDIUM_WEEDS",
                "LARGE_WEEDS",
                "SPRAYED_WEEDS",
                name="weedstates",
                native_enum=False,
            ),
            nullable=True,
        ),
    )

    op.add_column("crops", sa.Column("nitrogen_per_kg_ha", sa.Float(), nullable=True))

    op.create_table(
        "precision_farmland_states",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nitrogen_level", sa.Integer(), nullable=True),
        sa.Column("ph_level", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["id"], ["farmlands.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.add_column(
        "season_farmlands",
        sa.Column("limed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column("slurry", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column("manure", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column("plowed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "season_farmlands",
        sa.Column("needs_plowing", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.execute(
        """
        UPDATE season_farmlands
        SET plowed = true
        WHERE id IN (
            SELECT season_farmland_id FROM season_farmland_events WHERE kind = 'PLOWED'
        )
        """
    )
    op.execute(
        """
        UPDATE season_farmlands
        SET limed = true
        WHERE id IN (
            SELECT season_farmland_id FROM season_farmland_events WHERE kind = 'LIMED'
        )
        """
    )

    op.drop_table("nitrogen_layers")
    op.drop_table("season_farmland_events")

    op.drop_column("season_farmlands", "crop_status")
    op.drop_column("season_farmlands", "chopped_straw")
    op.drop_column("farmlands", "organic")
