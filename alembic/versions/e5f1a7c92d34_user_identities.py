"""user identities

Adds 'user_identities' and 'users.avatar_url', drops 'users.github_id', and makes
'users.email_address' non-unique and nullable. 'users.username' is only unique among password accounts.

Revision ID: e5f1a7c92d34
Revises: c3b7e1d52a90
Create Date: 2026-12-23 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e5f1a7c92d34'
down_revision: Union[str, None] = 'c3b7e1d52a90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Apply the schema changes only, existing rows are not copied or removed.
    """
    # The initial migration left these unnamed, so Postgres named them "<table>_<column>_key".
    op.drop_constraint("users_username_key", "users", type_="unique")
    op.drop_constraint("users_email_address_key", "users", type_="unique")
    op.drop_constraint("users_github_id_key", "users", type_="unique")
    op.drop_column("users", "github_id")
    op.alter_column("users", "email_address", existing_type=sa.String(length=255), nullable=True)
    op.add_column("users", sa.Column("avatar_url", sa.String(length=2048), nullable=True))
    op.create_index(
        "uq_users_username_password_account",
        "users",
        ["username"],
        unique=True,
        postgresql_where=sa.text("password IS NOT NULL"),
    )

    op.create_table(
        "user_identities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider", "provider_user_id", name="uq_user_identities_provider_user"
        ),
    )


def downgrade() -> None:
    """
    Restore the previous schema. Users with no email get a placeholder one so the column can be
    made required again, and the unique constraints fail if accounts now share a username or email.
    """
    op.drop_table("user_identities")

    op.drop_index("uq_users_username_password_account", table_name="users")
    op.drop_column("users", "avatar_url")
    op.execute(
        "UPDATE users SET email_address = CAST(id AS VARCHAR) || '@users.invalid' "
        "WHERE email_address IS NULL"
    )
    op.alter_column("users", "email_address", existing_type=sa.String(length=255), nullable=False)
    op.add_column("users", sa.Column("github_id", sa.Integer(), nullable=True))
    op.create_unique_constraint("users_github_id_key", "users", ["github_id"])
    op.create_unique_constraint("users_email_address_key", "users", ["email_address"])
    op.create_unique_constraint("users_username_key", "users", ["username"])
