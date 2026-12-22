-- STAND-IN for the service's Alembic migrations, used only by the agent's tests.
--
-- The agent never creates management tables: it expects the service to have run its
-- migrations, and reflects the tables at start-up. Until the service exists, this file
-- creates the tables the agent needs, in the shapes of architecture §4.2 and with the
-- agent grants of §4.1. It grows as the agent does. When the service's migrations
-- exist, the agent's tests apply them instead and this file is deleted.

SET ROLE fumbo_owner;
SET search_path = management;

-- Types -------------------------------------------------------------------------------------

CREATE TYPE user_role        AS ENUM ('superuser', 'admin', 'explorer');
CREATE TYPE table_visibility AS ENUM ('all', 'granted');
CREATE TYPE task_source      AS ENUM ('file', 'web_page', 'watched');
CREATE TYPE trigger_kind     AS ENUM ('one_off', 'recurring', 'file_arrival');
CREATE TYPE file_origin      AS ENUM ('upload', 'watched');
CREATE TYPE file_status      AS ENUM ('new', 'handled', 'unhandled', 'ignored');
CREATE TYPE source_kind      AS ENUM ('file', 'web_page');
CREATE TYPE run_trigger      AS ENUM ('one_off', 'recurring', 'file_arrival', 'rerun');
CREATE TYPE run_status       AS ENUM ('queued', 'running', 'awaiting_approval', 'completed',
                                      'failed', 'rolled_back', 'cancelled');
CREATE TYPE run_event_type   AS ENUM ('status', 'message', 'tool_call', 'tool_result', 'plan',
                                      'values', 'approval', 'error', 'summary', 'rollback');
CREATE TYPE row_change_kind  AS ENUM ('update', 'delete');
CREATE TYPE approval_status  AS ENUM ('pending', 'decided', 'timed_out', 'cancelled');
CREATE TYPE operation_kind   AS ENUM ('create_table', 'change_table', 'remove_table', 'add_column',
                                      'change_column', 'remove_column', 'insert_row', 'insert_rows',
                                      'update_rows', 'delete_rows');
CREATE TYPE operation_status AS ENUM ('proposed', 'approved', 'rejected', 'timed_out', 'cancelled',
                                      'applied', 'failed');
CREATE TYPE rollback_status  AS ENUM ('planning', 'awaiting_confirmation', 'cancelled', 'running',
                                      'completed', 'failed');
CREATE TYPE notification_kind AS ENUM ('approval_needed', 'run_failed', 'approval_timed_out',
                                       'unhandled_file');

-- Users and settings ------------------------------------------------------------------------

CREATE TABLE users (
    id                   uuid PRIMARY KEY DEFAULT uuidv7(),
    email                text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash        text NOT NULL,
    role                 user_role NOT NULL DEFAULT 'explorer',
    is_active            boolean NOT NULL DEFAULT true,
    must_change_password boolean NOT NULL DEFAULT false,
    session_version      integer NOT NULL DEFAULT 1,
    last_login_at        timestamptz,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_one_superuser ON users (role) WHERE role = 'superuser';

CREATE TABLE system_settings (
    id                        smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    is_setup_complete         boolean NOT NULL DEFAULT false,
    setup_completed_at        timestamptz,
    self_signup_enabled       boolean NOT NULL DEFAULT false,
    watch_interval_seconds    integer NOT NULL DEFAULT 60,
    approval_timeout_minutes  integer NOT NULL DEFAULT 60,
    email_on_approval_needed  boolean NOT NULL DEFAULT true,
    email_on_run_failed       boolean NOT NULL DEFAULT true,
    email_on_approval_timeout boolean NOT NULL DEFAULT true,
    email_on_unhandled_file   boolean NOT NULL DEFAULT true,
    new_table_visibility      table_visibility NOT NULL DEFAULT 'granted',
    home_dashboard_id         uuid,  -- references dashboards once the service has them (F20)
    updated_by                uuid REFERENCES users (id),
    updated_at                timestamptz NOT NULL DEFAULT now()
);
INSERT INTO system_settings DEFAULT VALUES;

-- Files, tasks and sources ------------------------------------------------------------------

CREATE TABLE files (
    id            uuid PRIMARY KEY DEFAULT uuidv7(),
    origin        file_origin NOT NULL,
    path          text NOT NULL,
    original_name text NOT NULL,
    sha256        text NOT NULL,
    size_bytes    bigint NOT NULL,
    mime_type     text,
    status        file_status NOT NULL DEFAULT 'new',
    uploaded_by   uuid REFERENCES users (id),
    discovered_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (origin, path, sha256)
);

CREATE TABLE tasks (
    id                   uuid PRIMARY KEY DEFAULT uuidv7(),
    name                 text NOT NULL,
    description          text NOT NULL DEFAULT '',
    source               task_source NOT NULL,
    upload_id            uuid REFERENCES files (id),
    source_path          text,
    source_url           text,
    watch_pattern        text,
    trigger              trigger_kind NOT NULL,
    cron                 text,
    timezone             text NOT NULL DEFAULT 'UTC',
    next_run_at          timestamptz,
    last_run_number      integer NOT NULL DEFAULT 0,
    special_instructions text NOT NULL DEFAULT '',
    is_enabled           boolean NOT NULL DEFAULT true,
    created_by           uuid REFERENCES users (id),
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    deleted_at           timestamptz,
    CONSTRAINT tasks_file_arrival_iff_watched CHECK ((trigger = 'file_arrival') = (source = 'watched')),
    CONSTRAINT tasks_watched_has_pattern      CHECK (source <> 'watched' OR watch_pattern IS NOT NULL),
    CONSTRAINT tasks_recurring_has_cron       CHECK (trigger <> 'recurring' OR cron IS NOT NULL),
    CONSTRAINT tasks_web_page_has_url         CHECK (source <> 'web_page' OR source_url IS NOT NULL),
    CONSTRAINT tasks_file_has_one_location    CHECK (source <> 'file' OR num_nonnulls(upload_id, source_path) = 1)
);
CREATE UNIQUE INDEX tasks_name_unique ON tasks (name) WHERE deleted_at IS NULL;

CREATE TABLE sources (
    id            uuid PRIMARY KEY DEFAULT uuidv7(),
    kind          source_kind NOT NULL,
    origin_uri    text NOT NULL,
    sha256        text NOT NULL,
    snapshot_path text NOT NULL,
    mime_type     text,
    size_bytes    bigint NOT NULL,
    sections      jsonb NOT NULL DEFAULT '[]',
    retrieved_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (sha256, origin_uri)
);

-- Runs --------------------------------------------------------------------------------------

CREATE TABLE runs (
    id                  uuid PRIMARY KEY DEFAULT uuidv7(),
    task_id             uuid NOT NULL REFERENCES tasks (id),
    number              integer NOT NULL,
    trigger             run_trigger NOT NULL,
    trigger_file_id     uuid REFERENCES files (id),
    rerun_of_id         uuid REFERENCES runs (id),
    triggered_by        uuid REFERENCES users (id),
    source_id           uuid REFERENCES sources (id),
    status              run_status NOT NULL DEFAULT 'queued',
    queued_at           timestamptz NOT NULL DEFAULT now(),
    dispatched_at       timestamptz,
    started_at          timestamptz,
    heartbeat_at        timestamptz,
    recoveries          integer NOT NULL DEFAULT 0,
    cancel_requested_at timestamptz,
    cancelled_by        uuid REFERENCES users (id),
    finished_at         timestamptz,
    error               text,
    summary             jsonb,
    UNIQUE (task_id, number)
);
CREATE UNIQUE INDEX runs_one_active_per_task ON runs (task_id)
    WHERE status IN ('running', 'awaiting_approval') OR (status = 'queued' AND dispatched_at IS NOT NULL);
CREATE INDEX runs_status_queued_at ON runs (status, queued_at);
CREATE INDEX runs_task_queued_at   ON runs (task_id, queued_at DESC);

CREATE TABLE run_events (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id     uuid NOT NULL REFERENCES runs (id),
    seq        integer NOT NULL,
    type       run_event_type NOT NULL,
    payload    jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, seq)
);

-- Approvals and operations ------------------------------------------------------------------

CREATE TABLE approvals (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    run_id       uuid NOT NULL REFERENCES runs (id),
    status       approval_status NOT NULL DEFAULT 'pending',
    interrupt    jsonb NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    resolved_at  timestamptz
);
CREATE INDEX approvals_status_expires_at ON approvals (status, expires_at);

CREATE TABLE operations (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    run_id       uuid NOT NULL REFERENCES runs (id),
    approval_id  uuid REFERENCES approvals (id),
    seq          integer NOT NULL,
    tool_call_id text NOT NULL,
    kind         operation_kind NOT NULL,
    args         jsonb NOT NULL,
    args_digest  text NOT NULL,
    preview      jsonb,
    target_rows  jsonb,
    status       operation_status NOT NULL,
    decided_by   uuid REFERENCES users (id),
    decided_at   timestamptz,
    feedback     text,
    result       jsonb,
    error        text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    applied_at   timestamptz,
    UNIQUE (run_id, tool_call_id)
);
CREATE INDEX operations_result_table ON operations ((result ->> 'table_id'), applied_at);

-- Rollbacks ---------------------------------------------------------------------------------

CREATE TABLE rollbacks (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    run_id       uuid NOT NULL REFERENCES runs (id),
    status       rollback_status NOT NULL DEFAULT 'planning',
    plan         jsonb,
    requested_by uuid REFERENCES users (id),
    requested_at timestamptz NOT NULL DEFAULT now(),
    confirmed_by uuid REFERENCES users (id),
    confirmed_at timestamptz,
    started_at   timestamptz,
    heartbeat_at timestamptz,
    finished_at  timestamptz,
    error        text
);

-- Notifications -----------------------------------------------------------------------------

CREATE TABLE notifications (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    user_id      uuid NOT NULL REFERENCES users (id),
    kind         notification_kind NOT NULL,
    title        text NOT NULL,
    body         text NOT NULL DEFAULT '',
    run_id       uuid REFERENCES runs (id),
    approval_id  uuid REFERENCES approvals (id),
    file_id      uuid REFERENCES files (id),
    email_wanted boolean NOT NULL,
    emailed_at   timestamptz,
    read_at      timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_user_created_at ON notifications (user_id, created_at DESC);

-- Schema description and change journal -----------------------------------------------------

CREATE TABLE data_tables (
    id                  uuid PRIMARY KEY DEFAULT uuidv7(),
    name                text NOT NULL,
    title               text NOT NULL,
    description         text NOT NULL,
    visibility          table_visibility NOT NULL,
    search_vector       tsvector,
    suggested_layout    jsonb,
    suggested_layout_at timestamptz,
    created_by_run_id   uuid REFERENCES runs (id),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    removed_at          timestamptz
);
CREATE UNIQUE INDEX data_tables_name_unique ON data_tables (name) WHERE removed_at IS NULL;
CREATE INDEX data_tables_search ON data_tables USING gin (search_vector);

CREATE TABLE data_columns (
    id                   uuid PRIMARY KEY DEFAULT uuidv7(),
    table_id             uuid NOT NULL REFERENCES data_tables (id),
    name                 text NOT NULL,
    title                text NOT NULL,
    description          text NOT NULL,
    json_type            text NOT NULL,
    format               text,
    sql_type             text NOT NULL,
    nullable             boolean NOT NULL,
    is_primary_key       boolean NOT NULL,
    references_column_id uuid REFERENCES data_columns (id),
    ordinal              integer NOT NULL,
    created_by_run_id    uuid REFERENCES runs (id),
    removed_at           timestamptz
);
CREATE UNIQUE INDEX data_columns_name_unique ON data_columns (table_id, name) WHERE removed_at IS NULL;

CREATE TABLE schema_changes (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id        uuid NOT NULL REFERENCES runs (id),
    operation_id  uuid REFERENCES operations (id),
    table_id      uuid NOT NULL REFERENCES data_tables (id),
    column_id     uuid REFERENCES data_columns (id),
    change        text NOT NULL,
    patch         jsonb NOT NULL,
    inverse_patch jsonb NOT NULL,
    ddl           text NOT NULL,
    inverse_ddl   text NOT NULL,
    archive_ref   text,
    applied_at    timestamptz NOT NULL DEFAULT now(),
    reverted_by   uuid REFERENCES rollbacks (id)
);
CREATE INDEX schema_changes_run ON schema_changes (run_id);
CREATE INDEX schema_changes_table ON schema_changes (table_id);

CREATE TABLE row_changes (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         uuid NOT NULL REFERENCES runs (id),
    operation_id   uuid REFERENCES operations (id),
    table_id       uuid NOT NULL REFERENCES data_tables (id),
    row_id         bigint NOT NULL,
    kind           row_change_kind NOT NULL,
    is_revision    boolean NOT NULL DEFAULT false,
    source_section integer,
    before         jsonb NOT NULL,
    after          jsonb,
    changed_at     timestamptz NOT NULL DEFAULT now(),
    reverted_by    uuid REFERENCES rollbacks (id)
);
CREATE INDEX row_changes_table_row ON row_changes (table_id, row_id);
CREATE INDEX row_changes_run ON row_changes (run_id);

-- The agent's grants (architecture §4.1) ----------------------------------------------------

GRANT SELECT (id, email, role, is_active) ON users TO fumbo_agent;
GRANT SELECT ON system_settings TO fumbo_agent;
GRANT SELECT, UPDATE (next_run_at, last_run_number) ON tasks TO fumbo_agent;
GRANT SELECT, INSERT, UPDATE ON files, sources, runs, run_events, notifications, approvals, operations, rollbacks,
    data_tables, data_columns, schema_changes, row_changes TO fumbo_agent;
GRANT REFERENCES ON runs TO fumbo_agent;

RESET search_path;
RESET ROLE;
