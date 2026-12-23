"""Create the management schema: everything the agent and the admin side need.

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENUMS = {
    "user_role": ("superuser", "admin", "explorer"),
    "table_visibility": ("all", "granted"),
    "task_source": ("file", "web_page", "watched"),
    "trigger_kind": ("one_off", "recurring", "file_arrival"),
    "file_origin": ("upload", "watched"),
    "file_status": ("new", "handled", "unhandled", "ignored"),
    "source_kind": ("file", "web_page"),
    "run_trigger": ("one_off", "recurring", "file_arrival", "rerun"),
    "run_status": (
        "queued",
        "running",
        "awaiting_approval",
        "completed",
        "failed",
        "rolled_back",
        "cancelled",
    ),
    "run_event_type": (
        "status",
        "message",
        "tool_call",
        "tool_result",
        "plan",
        "values",
        "approval",
        "error",
        "summary",
        "rollback",
    ),
    "approval_status": ("pending", "decided", "timed_out", "cancelled"),
    "operation_kind": (
        "create_table",
        "change_table",
        "remove_table",
        "add_column",
        "change_column",
        "remove_column",
        "insert_row",
        "insert_rows",
        "update_rows",
        "delete_rows",
    ),
    "operation_status": (
        "proposed",
        "approved",
        "rejected",
        "timed_out",
        "cancelled",
        "applied",
        "failed",
    ),
    "rollback_status": (
        "planning",
        "awaiting_confirmation",
        "cancelled",
        "running",
        "completed",
        "failed",
    ),
    "notification_kind": ("approval_needed", "run_failed", "approval_timed_out", "unhandled_file"),
    "row_change_kind": ("update", "delete"),
}

# The agent's grants (architecture §4.1). It never deletes, and can't read password hashes.
_AGENT_WRITES = (
    "files",
    "sources",
    "runs",
    "run_events",
    "approvals",
    "operations",
    "rollbacks",
    "notifications",
    "data_tables",
    "data_columns",
    "schema_changes",
    "row_changes",
)
_TABLES = ("users", "system_settings", "tasks", *_AGENT_WRITES)


def _enum(name: str) -> postgresql.ENUM:
    """Return an enum that `upgrade` creates once, as several tables can use it."""
    return postgresql.ENUM(*_ENUMS[name], name=name, schema="management", create_type=False)


def upgrade() -> None:
    for name in _ENUMS:
        _enum(name).create(op.get_bind())
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("kind", _enum("source_kind"), nullable=False),
        sa.Column("origin_uri", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("snapshot_path", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "sections", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("sources_pkey")),
        sa.UniqueConstraint("sha256", "origin_uri", name=op.f("sources_sha256_origin_uri_key")),
        schema="management",
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", _enum("user_role"), server_default="explorer", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("session_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("users_email_check")),
        sa.PrimaryKeyConstraint("id", name=op.f("users_pkey")),
        sa.UniqueConstraint("email", name=op.f("users_email_key")),
        schema="management",
    )
    op.create_index(
        "users_one_superuser",
        "users",
        ["role"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("role = 'superuser'"),
    )
    op.create_table(
        "files",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("origin", _enum("file_origin"), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("original_name", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("mime_type", sa.Text(), nullable=True),
        sa.Column("status", _enum("file_status"), server_default="new", nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        sa.Column(
            "discovered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["management.users.id"], name=op.f("files_uploaded_by_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("files_pkey")),
        sa.UniqueConstraint("origin", "path", "sha256", name=op.f("files_origin_path_sha256_key")),
        schema="management",
    )
    op.create_table(
        "system_settings",
        sa.Column(
            "id",
            sa.SmallInteger(),
            server_default=sa.text("1"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "is_setup_complete", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("setup_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "self_signup_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "watch_interval_seconds", sa.Integer(), server_default=sa.text("60"), nullable=False
        ),
        sa.Column(
            "approval_timeout_minutes", sa.Integer(), server_default=sa.text("60"), nullable=False
        ),
        sa.Column(
            "email_on_approval_needed", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "email_on_run_failed", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "email_on_approval_timeout",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "email_on_unhandled_file", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "new_table_visibility",
            _enum("table_visibility"),
            server_default="granted",
            nullable=False,
        ),
        sa.Column("home_dashboard_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("system_settings_id_check")),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["management.users.id"], name=op.f("system_settings_updated_by_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("system_settings_pkey")),
        schema="management",
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("source", _enum("task_source"), nullable=False),
        sa.Column("upload_id", sa.Uuid(), nullable=True),
        sa.Column("source_path", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("watch_pattern", sa.Text(), nullable=True),
        sa.Column("trigger", _enum("trigger_kind"), nullable=False),
        sa.Column("cron", sa.Text(), nullable=True),
        sa.Column("timezone", sa.Text(), server_default="UTC", nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_number", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("special_instructions", sa.Text(), server_default="", nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(trigger = 'file_arrival') = (source = 'watched')",
            name=op.f("tasks_file_arrival_iff_watched"),
        ),
        sa.CheckConstraint(
            "source <> 'file' OR num_nonnulls(upload_id, source_path) = 1",
            name=op.f("tasks_file_has_one_location"),
        ),
        sa.CheckConstraint(
            "source <> 'watched' OR watch_pattern IS NOT NULL",
            name=op.f("tasks_watched_has_pattern"),
        ),
        sa.CheckConstraint(
            "source <> 'web_page' OR source_url IS NOT NULL", name=op.f("tasks_web_page_has_url")
        ),
        sa.CheckConstraint(
            "trigger <> 'recurring' OR cron IS NOT NULL", name=op.f("tasks_recurring_has_cron")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["management.users.id"], name=op.f("tasks_created_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["upload_id"], ["management.files.id"], name=op.f("tasks_upload_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("tasks_pkey")),
        schema="management",
    )
    op.create_index(
        "tasks_name_unique",
        "tasks",
        ["name"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("trigger", _enum("run_trigger"), nullable=False),
        sa.Column("trigger_file_id", sa.Uuid(), nullable=True),
        sa.Column("rerun_of_id", sa.Uuid(), nullable=True),
        sa.Column("triggered_by", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("status", _enum("run_status"), server_default="queued", nullable=False),
        sa.Column(
            "queued_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recoveries", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["cancelled_by"], ["management.users.id"], name=op.f("runs_cancelled_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["rerun_of_id"], ["management.runs.id"], name=op.f("runs_rerun_of_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["management.sources.id"], name=op.f("runs_source_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["management.tasks.id"], name=op.f("runs_task_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["trigger_file_id"], ["management.files.id"], name=op.f("runs_trigger_file_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["triggered_by"], ["management.users.id"], name=op.f("runs_triggered_by_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("runs_pkey")),
        sa.UniqueConstraint("task_id", "number", name=op.f("runs_task_id_number_key")),
        schema="management",
    )
    op.create_index(
        "runs_one_active_per_task",
        "runs",
        ["task_id"],
        unique=True,
        schema="management",
        postgresql_where=sa.text(
            "status IN ('running', 'awaiting_approval')"
            " OR (status = 'queued' AND dispatched_at IS NOT NULL)"
        ),
    )
    op.create_index(
        "runs_status_queued_at", "runs", ["status", "queued_at"], unique=False, schema="management"
    )
    op.create_index(
        "runs_task_queued_at",
        "runs",
        ["task_id", sa.literal_column("queued_at DESC")],
        unique=False,
        schema="management",
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("status", _enum("approval_status"), server_default="pending", nullable=False),
        sa.Column("interrupt", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("approvals_run_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("approvals_pkey")),
        schema="management",
    )
    op.create_index("approvals_run", "approvals", ["run_id"], unique=False, schema="management")
    op.create_index(
        "approvals_status_expires_at",
        "approvals",
        ["status", "expires_at"],
        unique=False,
        schema="management",
    )
    op.create_table(
        "data_tables",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("visibility", _enum("table_visibility"), nullable=False),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column("suggested_layout", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("suggested_layout_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_run_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by_run_id"],
            ["management.runs.id"],
            name=op.f("data_tables_created_by_run_id_fkey"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("data_tables_pkey")),
        schema="management",
    )
    op.create_index(
        "data_tables_name_unique",
        "data_tables",
        ["name"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("removed_at IS NULL"),
    )
    op.create_index(
        "data_tables_search",
        "data_tables",
        ["search_vector"],
        unique=False,
        schema="management",
        postgresql_using="gin",
    )
    op.create_table(
        "rollbacks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("status", _enum("rollback_status"), server_default="planning", nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("confirmed_by", sa.Uuid(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["confirmed_by"], ["management.users.id"], name=op.f("rollbacks_confirmed_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["management.users.id"], name=op.f("rollbacks_requested_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("rollbacks_run_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("rollbacks_pkey")),
        schema="management",
    )
    op.create_index("rollbacks_run", "rollbacks", ["run_id"], unique=False, schema="management")
    op.create_table(
        "run_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("type", _enum("run_event_type"), nullable=False),
        sa.Column(
            "payload", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("run_events_run_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("run_events_pkey")),
        sa.UniqueConstraint("run_id", "seq", name=op.f("run_events_run_id_seq_key")),
        schema="management",
    )
    op.create_table(
        "data_columns",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("json_type", sa.Text(), nullable=False),
        sa.Column("format", sa.Text(), nullable=True),
        sa.Column("sql_type", sa.Text(), nullable=False),
        sa.Column("nullable", sa.Boolean(), nullable=False),
        sa.Column("is_primary_key", sa.Boolean(), nullable=False),
        sa.Column("references_column_id", sa.Uuid(), nullable=True),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("created_by_run_id", sa.Uuid(), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by_run_id"],
            ["management.runs.id"],
            name=op.f("data_columns_created_by_run_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["references_column_id"],
            ["management.data_columns.id"],
            name=op.f("data_columns_references_column_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("data_columns_table_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("data_columns_pkey")),
        schema="management",
    )
    op.create_index(
        "data_columns_name_unique",
        "data_columns",
        ["table_id", "name"],
        unique=True,
        schema="management",
        postgresql_where=sa.text("removed_at IS NULL"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", _enum("notification_kind"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("file_id", sa.Uuid(), nullable=True),
        sa.Column("email_wanted", sa.Boolean(), nullable=False),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["management.approvals.id"],
            name=op.f("notifications_approval_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["management.files.id"], name=op.f("notifications_file_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("notifications_run_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["management.users.id"], name=op.f("notifications_user_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("notifications_pkey")),
        schema="management",
    )
    op.create_index(
        "notifications_user_created_at",
        "notifications",
        ["user_id", sa.literal_column("created_at DESC")],
        unique=False,
        schema="management",
    )
    op.create_table(
        "operations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("tool_call_id", sa.Text(), nullable=False),
        sa.Column("kind", _enum("operation_kind"), nullable=False),
        sa.Column("args", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("args_digest", sa.Text(), nullable=False),
        sa.Column("preview", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("target_rows", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", _enum("operation_status"), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["approval_id"], ["management.approvals.id"], name=op.f("operations_approval_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["management.users.id"], name=op.f("operations_decided_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("operations_run_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("operations_pkey")),
        sa.UniqueConstraint(
            "run_id", "tool_call_id", name=op.f("operations_run_id_tool_call_id_key")
        ),
        schema="management",
    )
    op.create_index(
        "operations_approval", "operations", ["approval_id"], unique=False, schema="management"
    )
    op.create_index(
        "operations_result_table",
        "operations",
        [sa.literal_column("(result ->> 'table_id')"), "applied_at"],
        unique=False,
        schema="management",
    )
    op.create_table(
        "row_changes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=True),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("row_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", _enum("row_change_kind"), nullable=False),
        sa.Column("is_revision", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("source_section", sa.Integer(), nullable=True),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reverted_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["management.operations.id"],
            name=op.f("row_changes_operation_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["reverted_by"], ["management.rollbacks.id"], name=op.f("row_changes_reverted_by_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("row_changes_run_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("row_changes_table_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("row_changes_pkey")),
        schema="management",
    )
    op.create_index("row_changes_run", "row_changes", ["run_id"], unique=False, schema="management")
    op.create_index(
        "row_changes_table_row",
        "row_changes",
        ["table_id", "row_id"],
        unique=False,
        schema="management",
    )
    op.create_table(
        "schema_changes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=True),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("column_id", sa.Uuid(), nullable=True),
        sa.Column("change", sa.Text(), nullable=False),
        sa.Column("patch", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("inverse_patch", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ddl", sa.Text(), nullable=False),
        sa.Column("inverse_ddl", sa.Text(), nullable=False),
        sa.Column("archive_ref", sa.Text(), nullable=True),
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reverted_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["column_id"],
            ["management.data_columns.id"],
            name=op.f("schema_changes_column_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["management.operations.id"],
            name=op.f("schema_changes_operation_id_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["reverted_by"],
            ["management.rollbacks.id"],
            name=op.f("schema_changes_reverted_by_fkey"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["management.runs.id"], name=op.f("schema_changes_run_id_fkey")
        ),
        sa.ForeignKeyConstraint(
            ["table_id"], ["management.data_tables.id"], name=op.f("schema_changes_table_id_fkey")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("schema_changes_pkey")),
        schema="management",
    )
    op.create_index(
        "schema_changes_run", "schema_changes", ["run_id"], unique=False, schema="management"
    )
    op.create_index(
        "schema_changes_table", "schema_changes", ["table_id"], unique=False, schema="management"
    )
    op.execute("INSERT INTO management.system_settings DEFAULT VALUES")

    for table in _TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON management.{table} TO fumbo_service")
    for table in _AGENT_WRITES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON management.{table} TO fumbo_agent")
    op.execute("GRANT REFERENCES ON management.runs TO fumbo_agent")
    op.execute("GRANT SELECT ON management.system_settings TO fumbo_agent")
    op.execute(
        "GRANT SELECT, UPDATE (next_run_at, last_run_number) ON management.tasks TO fumbo_agent"
    )
    op.execute("GRANT SELECT (id, email, role, is_active) ON management.users TO fumbo_agent")


def downgrade() -> None:
    op.drop_table("schema_changes", schema="management")
    op.drop_table("row_changes", schema="management")
    op.drop_table("operations", schema="management")
    op.drop_table("notifications", schema="management")
    op.drop_table("data_columns", schema="management")
    op.drop_table("run_events", schema="management")
    op.drop_table("rollbacks", schema="management")
    op.drop_table("data_tables", schema="management")
    op.drop_table("approvals", schema="management")
    op.drop_table("runs", schema="management")
    op.drop_table("tasks", schema="management")
    op.drop_table("system_settings", schema="management")
    op.drop_table("files", schema="management")
    op.drop_table("users", schema="management")
    op.drop_table("sources", schema="management")
    for name in _ENUMS:
        _enum(name).drop(op.get_bind())
