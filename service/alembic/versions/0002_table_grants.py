"""Let explorers be given access to tables.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "table_grants",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["management.users.id"], name=op.f("table_grants_user_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("table_grants_table_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"], ["management.users.id"], name=op.f("table_grants_granted_by_fkey")
        ),
        sa.PrimaryKeyConstraint("user_id", "table_id", name=op.f("table_grants_pkey")),
        schema="management",
    )
    op.create_index(
        "table_grants_table", "table_grants", ["table_id"], unique=False, schema="management"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON management.table_grants TO fumbo_service")


def downgrade() -> None:
    op.drop_table("table_grants", schema="management")
