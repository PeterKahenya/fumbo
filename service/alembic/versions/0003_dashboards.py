"""Give everyone dashboards.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENUMS = {
    "dashboard_scope": ("personal", "shared"),
    "time_range": ("all", "1m", "3m", "6m", "1y", "2y"),
    "widget_kind": ("chart", "table", "raw_rows", "stat", "generated_ui", "text"),
    "widget_origin": ("ai_layout", "user", "pinned_answer"),
}
_TABLES = ("dashboards", "widgets", "widget_tables")


def _enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*_ENUMS[name], name=name, schema="management", create_type=False)


def _moment(name: str) -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    for name in _ENUMS:
        _enum(name).create(op.get_bind())
    op.create_table(
        "dashboards",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("scope", _enum("dashboard_scope"), server_default="personal", nullable=False),
        sa.Column("data_table_id", sa.Uuid(), nullable=True),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("time_range", _enum("time_range"), server_default="all", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        _moment("created_at"),
        _moment("updated_at"),
        sa.CheckConstraint(
            "(scope = 'shared') = (published_at IS NOT NULL)",
            name=op.f("dashboards_shared_check"),
        ),
        sa.CheckConstraint(
            "scope = 'personal' OR (data_table_id IS NULL AND NOT is_default)",
            name=op.f("dashboards_personal_check"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["management.users.id"], name=op.f("dashboards_owner_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["data_table_id"],
            ["management.data_tables.id"],
            name=op.f("dashboards_data_table_id_fkey"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("dashboards_pkey")),
        schema="management",
    )
    op.create_index(
        "dashboards_one_default",
        "dashboards",
        ["owner_id"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("is_default"),
    )
    op.create_index(
        "dashboards_one_view",
        "dashboards",
        ["owner_id", "data_table_id"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("scope = 'personal'"),
    )
    op.create_table(
        "widgets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.Column("kind", _enum("widget_kind"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("layout", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("origin", _enum("widget_origin"), server_default="user", nullable=False),
        _moment("created_at"),
        _moment("updated_at"),
        sa.ForeignKeyConstraint(
            ["dashboard_id"],
            ["management.dashboards.id"],
            name=op.f("widgets_dashboard_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("widgets_pkey")),
        schema="management",
    )
    op.create_index("widgets_dashboard", "widgets", ["dashboard_id"], schema="management")
    op.create_table(
        "widget_tables",
        sa.Column("widget_id", sa.Uuid(), nullable=False),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["widget_id"],
            ["management.widgets.id"],
            name=op.f("widget_tables_widget_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("widget_tables_table_id_fkey")
        ),
        sa.PrimaryKeyConstraint("widget_id", "table_id", name=op.f("widget_tables_pkey")),
        schema="management",
    )
    op.create_index("widget_tables_table", "widget_tables", ["table_id"], schema="management")
    op.create_foreign_key(
        op.f("system_settings_home_dashboard_id_fkey"),
        "system_settings",
        "dashboards",
        ["home_dashboard_id"],
        ["id"],
        source_schema="management",
        referent_schema="management",
        ondelete="SET NULL",
    )
    for table in _TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON management.{table} TO fumbo_service")


def downgrade() -> None:
    op.drop_constraint(
        op.f("system_settings_home_dashboard_id_fkey"),
        "system_settings",
        schema="management",
        type_="foreignkey",
    )
    op.execute("UPDATE management.system_settings SET home_dashboard_id = NULL")
    for table in reversed(_TABLES):
        op.drop_table(table, schema="management")
    for name in _ENUMS:
        _enum(name).drop(op.get_bind())
