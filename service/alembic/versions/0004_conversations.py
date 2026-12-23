"""Let people ask questions, and pin the answers.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("conversations", "messages", "message_tables")
_ROLE = postgresql.ENUM(
    "user", "assistant", name="message_role", schema="management", create_type=False
)


def _moment(name: str) -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    _ROLE.create(op.get_bind())
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), server_default=sa.text("''"), nullable=False),
        _moment("created_at"),
        _moment("updated_at"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["management.users.id"], name=op.f("conversations_user_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("conversations_pkey")),
        schema="management",
    )
    op.create_index(
        "conversations_user", "conversations", ["user_id", "updated_at"], schema="management"
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", _ROLE, nullable=False),
        sa.Column("parts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _moment("created_at"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["management.conversations.id"],
            name=op.f("messages_conversation_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("messages_pkey")),
        schema="management",
    )
    op.create_index("messages_conversation", "messages", ["conversation_id"], schema="management")
    op.create_table(
        "message_tables",
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("part", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["management.messages.id"],
            name=op.f("message_tables_message_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("message_tables_table_id_fkey")
        ),
        sa.PrimaryKeyConstraint("message_id", "part", "table_id", name=op.f("message_tables_pkey")),
        schema="management",
    )
    op.add_column(
        "widgets",
        sa.Column("pinned_from_message_id", sa.Uuid(), nullable=True),
        schema="management",
    )
    op.create_foreign_key(
        op.f("widgets_pinned_from_message_id_fkey"),
        "widgets",
        "messages",
        ["pinned_from_message_id"],
        ["id"],
        source_schema="management",
        referent_schema="management",
        ondelete="SET NULL",
    )
    for table in _TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON management.{table} TO fumbo_service")


def downgrade() -> None:
    op.drop_column("widgets", "pinned_from_message_id", schema="management")
    for table in reversed(_TABLES):
        op.drop_table(table, schema="management")
    _ROLE.drop(op.get_bind())
