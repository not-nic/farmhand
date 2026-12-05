"""convert fields to farmlands

Revision ID: 0dd18ae48769
Revises: d13a22b8b4c3
Create Date: 2026-12-05 15:47:22.308677

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0dd18ae48769'
down_revision: Union[str, None] = 'd13a22b8b4c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    # ### drop the old field hierarchy (children before parents) ###
    op.drop_table("field_crops")
    op.drop_table("base_game_fields")
    op.drop_table("precision_farming_fields")
    op.drop_index(op.f("ix_fields_number"), table_name="fields")
    op.drop_table("fields")

    # ### snapshot columns added to farms for the map a farm was created from ###
    op.add_column("farms", sa.Column("map_category", sa.String(length=100), nullable=True))
    op.add_column("farms", sa.Column("map_width", sa.Integer(), nullable=True))
    op.add_column("farms", sa.Column("map_height", sa.Integer(), nullable=True))
    op.add_column("farms", sa.Column("map_overview_uri", sa.String(length=500), nullable=True))
    op.add_column("farms", sa.Column("map_icon_uri", sa.String(length=500), nullable=True))

    # ### create the new farmland hierarchy ###
    op.create_table(
        "farmlands",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("size_ha", sa.Numeric(10, 2), nullable=True),
        sa.Column("price_per_ha", sa.Numeric(10, 2), nullable=True),
        sa.Column("price_scale", sa.Numeric(10, 2), nullable=True),
        sa.Column("starting", sa.Boolean(), nullable=False),
        sa.Column("owned", sa.Boolean(), nullable=False),
        sa.Column("coordinates", sa.JSON(), nullable=True),
        sa.Column("soil_types", sa.JSON(), nullable=True),
        sa.Column("area_types", sa.JSON(), nullable=True),
        sa.Column("plowed", sa.Boolean(), nullable=True),
        sa.Column("rolled", sa.Boolean(), nullable=True),
        sa.Column("mulched", sa.Boolean(), nullable=True),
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
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("farm_id", "number", name="uq_farmlands_farm_id_number"),
    )
    op.create_index(op.f("ix_farmlands_number"), "farmlands", ["number"], unique=False)

    op.create_table(
        "base_game_farmland_states",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "fertilized",
            sa.Enum(
                "ZER0_PERCENT",
                "FIFTY_PERCENT",
                "ONE_HUNDRED_PERCENT",
                name="fertilizerstates",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("limed", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["id"], ["farmlands.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "precision_farmland_states",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nitrogen_level", sa.Integer(), nullable=True),
        sa.Column("ph_level", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["id"], ["farmlands.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """
    """
    # ### drop the farmland hierarchy ###
    op.drop_table("precision_farmland_states")
    op.drop_table("base_game_farmland_states")
    op.drop_index(op.f("ix_farmlands_number"), table_name="farmlands")
    op.drop_table("farmlands")

    # ### drop the map snapshot columns from farms ###
    op.drop_column("farms", "map_icon_uri")
    op.drop_column("farms", "map_overview_uri")
    op.drop_column("farms", "map_height")
    op.drop_column("farms", "map_width")
    op.drop_column("farms", "map_category")

    # ### recreate the old field hierarchy ###
    op.create_table(
        "fields",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("size", sa.Double(), nullable=True),
        sa.Column("ground_type", sa.String(length=50), nullable=True),
        sa.Column("owned", sa.Boolean(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column(
            "field_type",
            sa.Enum("PRECISION_FARMING_FIELD", "BASE_FIELD", name="fieldtypes", native_enum=False),
            nullable=False,
        ),
        sa.Column("plowed", sa.Boolean(), nullable=True),
        sa.Column("rolled", sa.Boolean(), nullable=True),
        sa.Column("mulched", sa.Boolean(), nullable=True),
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
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fields_number"), "fields", ["number"], unique=False)

    op.create_table(
        "base_game_fields",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "fertilized",
            sa.Enum(
                "ZER0_PERCENT",
                "FIFTY_PERCENT",
                "ONE_HUNDRED_PERCENT",
                name="fertilizerstates",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("limed", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["id"], ["fields.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "field_crops",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("field_id", sa.UUID(), nullable=False),
        sa.Column("crop_id", sa.Integer(), nullable=False),
        sa.Column("planted_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["crop_id"], ["crops.id"]),
        sa.ForeignKeyConstraint(["field_id"], ["fields.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "precision_farming_fields",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nitrogen_level", sa.Integer(), nullable=True),
        sa.Column("ph_level", sa.Double(), nullable=True),
        sa.Column(
            "soil_type",
            sa.Enum("SANDY_LOAM", "LOAMY_SAND", "SILTY_CLAY", "LOAM", name="soiltypes", native_enum=False),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["id"], ["fields.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
