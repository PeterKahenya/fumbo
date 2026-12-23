/** Answers of the service, checked against the types the web expects of them. */
import { signedInUser, type Role, type SignedInUser } from "@/lib/types/auth";
import {
  approval,
  changeSummary,
  operation,
  type Approval,
  type ChangeSummary,
  type Operation,
  type Preview,
} from "@/lib/types/approvals";
import { explorerAccess, type ExplorerAccess } from "@/lib/types/access";
import {
  column,
  table,
  tableHistory,
  type Column,
  type Table,
  type TableHistory,
} from "@/lib/types/catalogue";
import { dashboard, widget, type Dashboard, type Widget } from "@/lib/types/dashboards";
import { provenance, rowPage, type Provenance, type RowPage } from "@/lib/types/data";
import { queryResult, type QueryResult } from "@/lib/types/widgets";
import { conversation, message, type Conversation, type Message } from "@/lib/types/conversations";
import { file, type StoredFile } from "@/lib/types/files";
import { found, home, type Found, type Home } from "@/lib/types/home";
import { notification, type Notification } from "@/lib/types/notifications";
import {
  listedRun,
  run,
  runEvent,
  type ListedRun,
  type Run,
  type RunEvent,
} from "@/lib/types/runs";
import { rollback, type Rollback } from "@/lib/types/rollbacks";
import { settings, type Settings } from "@/lib/types/settings";
import { task, type Task } from "@/lib/types/tasks";
import { user, type User } from "@/lib/types/users";

export const uuid = (n: number): string => `0198c5a0-0000-7000-8000-${String(n).padStart(12, "0")}`;

export function makeSignedInUser(role: Role, extra: Partial<SignedInUser> = {}): SignedInUser {
  return signedInUser.parse({
    id: uuid(1),
    name: "Amina Wanjiru",
    email: "amina.wanjiru@example.com",
    role,
    must_change_password: false,
    ...extra,
  });
}

export function makeUser(extra: Partial<User> = {}): User {
  return user.parse({
    id: uuid(2),
    name: "Brian Otieno",
    email: "brian.otieno@example.com",
    role: "admin",
    is_active: true,
    must_change_password: false,
    last_login_at: "2026-12-18T08:02:00Z",
    created_at: "2026-01-02T08:00:00Z",
    ...extra,
  });
}

export function makeSettings(extra: Partial<Settings> = {}): Settings {
  return settings.parse({
    is_setup_complete: true,
    setup_completed_at: "2026-01-02T08:00:00Z",
    self_signup_enabled: true,
    watch_interval_seconds: 300,
    approval_timeout_minutes: 60,
    email_on_approval_needed: true,
    email_on_run_failed: true,
    email_on_approval_timeout: false,
    email_on_unhandled_file: true,
    new_table_visibility: "granted",
    home_dashboard_id: null,
    updated_by: "Amina Wanjiru",
    updated_at: "2026-01-02T08:00:00Z",
    ...extra,
  });
}

export const theRun = {
  id: uuid(148),
  task: { id: uuid(50), name: "CBK weekly bulletin", is_deleted: false },
  number: 148,
};

export function makeListedRun(extra: Partial<ListedRun> = {}): ListedRun {
  return listedRun.parse({
    ...theRun,
    trigger: "recurring",
    status: "completed",
    queued_at: "2026-12-18T12:30:00Z",
    started_at: "2026-12-18T12:30:00Z",
    finished_at: "2026-12-18T12:32:14Z",
    cancel_requested_at: null,
    error: null,
    is_partly_rolled_back: false,
    changes: { inserted: 71, updated: 4, deleted: 0, already_stored: 6, structure: 1 },
    ...extra,
  });
}

export function makeRun(extra: Partial<Run> = {}): Run {
  return run.parse({
    ...makeListedRun(),
    triggered_by: null,
    cancelled_by: null,
    rerun_of: null,
    approval_id: null,
    rollback: null,
    trigger_file: null,
    source: {
      id: uuid(60),
      kind: "web_page",
      origin_uri: "https://www.centralbank.go.ke/weekly-bulletin",
      mime_type: "application/pdf",
      size_bytes: 120_000,
      sections: [
        { index: 1, title: "Exchange rates", pages: [2] },
        { index: 2, title: "Money markets", pages: [3] },
        { index: 3, title: "Reserves", pages: [4, 5] },
      ],
      retrieved_at: "2026-12-18T12:30:04Z",
    },
    summary: null,
    titles: {
      exchange_rates: { title: "Exchange rates", columns: { kes_per_unit: "KES per unit" } },
    },
    ...extra,
  });
}

/** Build a run's log from the type and content of each event. */
export function makeEvents(...events: [RunEvent["type"], Record<string, unknown>][]): RunEvent[] {
  return events.map(([type, payload], index) =>
    runEvent.parse({
      seq: index + 1,
      type,
      payload,
      created_at: new Date(Date.UTC(2026, 11, 18, 12, 30, index)).toISOString(),
    }),
  );
}

export function makeTask(extra: Partial<Task> = {}): Task {
  return task.parse({
    id: uuid(50),
    name: "CBK weekly bulletin",
    description: "Exchange rates and money markets.",
    source: "web_page",
    upload: null,
    source_path: null,
    source_url: "https://www.centralbank.go.ke/weekly-bulletin",
    watch_pattern: null,
    trigger: "recurring",
    cron: "30 15 * * 5",
    timezone: "Africa/Nairobi",
    next_run_at: "2026-12-25T12:30:00Z",
    is_enabled: true,
    latest_run: { id: uuid(148), number: 148, status: "completed" },
    table_count: 3,
    special_instructions: "Use the mean rate.",
    created_by: "Amina Wanjiru",
    created_at: "2026-01-02T08:00:00Z",
    updated_at: "2026-01-02T08:00:00Z",
    ...extra,
  });
}

export function makeFile(extra: Partial<StoredFile> = {}): StoredFile {
  return file.parse({
    id: uuid(70),
    name: "kra_revenue_q3_2026.pdf",
    watched_path: "inbox/kra_revenue_q3_2026.pdf",
    size_bytes: 2_200_000,
    mime_type: "application/pdf",
    status: "unhandled",
    discovered_at: "2026-12-18T05:40:00Z",
    ...extra,
  });
}

export function makeNotification(extra: Partial<Notification> = {}): Notification {
  return notification.parse({
    id: uuid(80),
    kind: "approval_needed",
    title: "CBK weekly bulletin #148 needs your decision",
    body: "Create a table: Foreign exchange reserves.",
    run_id: uuid(148),
    approval_id: uuid(90),
    file_id: null,
    read_at: null,
    created_at: "2026-12-18T07:58:00Z",
    ...extra,
  });
}

export function makeChange(extra: Partial<ChangeSummary> = {}): ChangeSummary {
  return changeSummary.parse({
    id: uuid(91),
    kind: "update_rows",
    status: "proposed",
    table_title: "Exchange rates",
    column_title: null,
    count: 4,
    is_revision: true,
    decided_by: null,
    decided_at: null,
    feedback: null,
    ...extra,
  });
}

export function makeOperation(
  extra: Partial<Omit<Operation, "preview">> & { preview?: Partial<Preview> } = {},
): Operation {
  return operation.parse({
    id: uuid(91),
    kind: "update_rows",
    status: "proposed",
    excerpt: { text: "US dollar 129.2875", is_cut_short: false },
    decided_by: null,
    decided_at: null,
    feedback: null,
    error: null,
    ...extra,
    preview: {
      table_title: "Exchange rates",
      reason: "The new bulletin corrects last week's rate.",
      section: { index: 1, title: "Indicative exchange rates", pages: [2] },
      description: null,
      columns: null,
      column_title: null,
      before: null,
      after: null,
      row_count: null,
      unconvertible: null,
      altered: null,
      archived_values: null,
      is_revision: true,
      filters: [{ title: "Date", op: "=", value: "2026-12-11" }],
      values: [{ title: "KES per unit", value: "129.2875" }],
      count: 4,
      sample: [
        {
          row_id: 7,
          key: [{ title: "Currency", value: "USD" }],
          before: [{ title: "KES per unit", value: "129.3100" }],
          after: [{ title: "KES per unit", value: "129.2875" }],
        },
      ],
      ...extra.preview,
    },
  });
}

export function makeApproval(extra: Partial<Approval> = {}): Approval {
  return approval.parse({
    id: uuid(90),
    run: theRun,
    status: "pending",
    requested_at: "2026-12-18T12:30:41Z",
    expires_at: "2026-12-18T13:30:41Z",
    resolved_at: null,
    seconds_left: 2_832,
    changes: [makeChange()],
    operations: [makeOperation()],
    ...extra,
  });
}

export function makeRollback(extra: Partial<Rollback> = {}): Rollback {
  return rollback.parse({
    id: uuid(95),
    run: theRun,
    status: "awaiting_confirmation",
    plan: {
      complete: true,
      reverts: [
        { change: "insert_rows", table: "Exchange rates", column: null, count: 71 },
        { change: "update_rows", table: "Exchange rates", column: null, count: 4 },
      ],
      blocked: [],
      warnings: [],
    },
    plan_digest: "abc",
    requested_by: "Amina Wanjiru",
    requested_at: "2026-12-18T13:00:00Z",
    confirmed_by: null,
    confirmed_at: null,
    started_at: null,
    finished_at: null,
    error: null,
    ...extra,
  });
}

export function makeColumn(extra: Partial<Column> = {}): Column {
  return column.parse({
    id: uuid(203),
    title: "Mean",
    description: "The average of buying and selling.",
    type: "number",
    format: null,
    decimals: 4,
    is_key: false,
    is_required: true,
    refers_to: null,
    ...extra,
  });
}

const dateColumn = makeColumn({
  id: uuid(201),
  title: "Date",
  description: "The day the rate applies to.",
  type: "string",
  format: "date",
  decimals: null,
  is_key: true,
});
const currencyColumn = makeColumn({
  id: uuid(202),
  title: "Currency",
  description: "Which currency the rate is for.",
  type: "string",
  decimals: null,
  is_key: true,
});

/** Exchange rates: a date, a currency and the mean rate. */
export function makeTable(extra: Partial<Table> = {}): Table {
  return table.parse({
    id: uuid(200),
    title: "Exchange rates",
    description: "Daily indicative rates of the Kenya shilling.",
    visibility: "all",
    filled_by: [{ id: uuid(50), name: "CBK weekly bulletin" }],
    column_count: 3,
    row_count: 18_204,
    row_count_is_estimate: false,
    last_changed_at: "2026-12-11T12:30:00Z",
    columns: [dateColumn, currencyColumn, makeColumn()],
    related: [],
    ...extra,
  });
}

export function makeRowPage(extra: Partial<RowPage> = {}): RowPage {
  return rowPage.parse({
    columns: makeTable().columns,
    rows: [
      { id: 12, values: ["2026-12-11", "US dollar", "129.3100"] },
      { id: 11, values: ["2026-12-11", "Euro", "151.4022"] },
    ],
    next: null,
    ...extra,
  });
}

export function makeProvenance(extra: Partial<Provenance> = {}): Provenance {
  return provenance.parse({
    run: { ...theRun, id: uuid(147), number: 147 },
    stored_at: "2026-12-11T12:30:00Z",
    source: {
      kind: "web_page",
      name: "https://www.centralbank.go.ke/weekly-bulletin",
      retrieved_at: "2026-12-11T12:30:00Z",
    },
    section: { index: 2, title: "Indicative exchange rates", pages: [2] },
    is_revised: false,
    pending_revision: null,
    ...extra,
  });
}

export function makeTableHistory(extra: Partial<TableHistory> = {}): TableHistory {
  const run = { ...theRun, id: uuid(147), number: 147 };
  const at = "2026-12-11T12:30:00Z";
  const nothing = { inserted: 0, updated: 0, deleted: 0, is_undone: false };
  return tableHistory.parse({
    runs: [
      { ...nothing, run, at, changes: [], inserted: 62, updated: 4 },
      {
        ...nothing,
        run: { ...run, id: uuid(36), number: 36 },
        at: "2026-03-13T12:30:00Z",
        changes: [{ kind: "add_column", column_title: "Mean" }],
        is_undone: true,
      },
    ],
    columns: [{ column_id: uuid(203), run, at }],
    ...extra,
  });
}

/** A line chart of the mean rate, a line for each currency. */
export const lineSpec = {
  kind: "chart",
  chart: "line",
  query: {
    table_id: uuid(200),
    select: [
      { column_id: uuid(201) },
      { column_id: uuid(203), agg: "avg" },
      { column_id: uuid(202) },
    ],
  },
  x: 0,
  y: [1],
  series: 2,
};

/** The latest mean rate. */
export const rateSpec = {
  kind: "stat",
  query: { table_id: uuid(200), select: [{ column_id: uuid(201) }, { column_id: uuid(203) }] },
  value: 1,
  time: 0,
  context: "Mean rate",
};

export function makeResult(extra: Partial<QueryResult> = {}): QueryResult {
  const [day, currency, mean] = makeTable().columns;
  return queryResult.parse({
    columns: [day, mean, currency],
    rows: [
      ["2026-12-11", "129.3300", "US dollar"],
      ["2026-12-11", "151.0000", "Euro"],
      ["2026-12-18", "129.3100", "US dollar"],
      ["2026-12-18", "151.4022", "Euro"],
    ],
    is_cut_short: false,
    ...extra,
  });
}

export function makeWidget(extra: Partial<Widget> = {}): Widget {
  return widget.parse({
    id: uuid(301),
    title: "Mean rate over time",
    spec: lineSpec,
    layout: { x: 0, y: 0, w: 6, h: 5 },
    origin: "user",
    ...extra,
  });
}

export function makeDashboard(extra: Partial<Dashboard> = {}): Dashboard {
  const widgets = extra.widgets ?? [makeWidget()];
  return dashboard.parse({
    id: uuid(300),
    title: "Macro weekly",
    scope: "personal",
    author: "Amina Wanjiru",
    table_id: null,
    is_default: false,
    updated_at: "2026-12-11T12:30:00Z",
    widget_count: widgets.length,
    pinned_count: widgets.filter(({ origin }) => origin === "pinned_answer").length,
    time_range: "all",
    can_edit: true,
    widgets,
    hidden_widget_count: 0,
    ...extra,
  });
}

export function makeExplorer(extra: Partial<ExplorerAccess> = {}): ExplorerAccess {
  return explorerAccess.parse({
    id: uuid(3),
    name: "Grace Njeri",
    email: "grace.njeri@example.com",
    table_ids: [],
    ...extra,
  });
}

/** Home as an admin sees it. */
export function makeHome(extra: Partial<Home> = {}): Home {
  const { widgets, ...macro } = makeDashboard({ scope: "shared", author: "Brian Otieno" });
  return home.parse({
    dashboard: { ...macro, widgets },
    recent_tables: [{ ...makeTable(), last_change: { inserted: 62, updated: 4, deleted: 0 } }],
    dashboards: [macro],
    admin: {
      active_runs: [
        {
          run: makeListedRun({ status: "running" }),
          progress: { done: 1, total: 4, current: "Store the rates in `exchange_rates`" },
        },
      ],
      approvals: { count: 2, soonest_expires_at: "2026-12-18T13:12:00Z" },
      unhandled_files: { count: 1, latest_name: "kra_revenue_q3_2026.pdf" },
      activity: [{ kind: "started", run: theRun, at: "2026-12-18T12:30:00Z", detail: null }],
    },
    ...extra,
  });
}

/** What an admin finds. */
export function makeFound(extra: Partial<Found> = {}): Found {
  const { id, title, description } = makeTable();
  return found.parse({
    tables: [{ id, title, description }],
    dashboards: [makeDashboard({ title: "Exchange desk" })],
    tasks: [makeTask()],
    runs: [makeListedRun()],
    ...extra,
  });
}

const exchangeRates = { id: uuid(200), title: "Exchange rates" };

/** The parts of an answer: words, a chart, what to ask next and what was looked at. */
export const answerParts = [
  { kind: "text", index: 0, tables: [exchangeRates], text: "The shilling has been **steady**." },
  {
    kind: "chart",
    index: 1,
    tables: [exchangeRates],
    title: "KES per US dollar, 2026",
    spec: lineSpec,
  },
  { kind: "follow_ups", index: 2, tables: [exchangeRates], questions: ["And the euro?"] },
  {
    kind: "trace",
    index: 3,
    tables: [exchangeRates],
    lines: ["Looked in Exchange rates", "Read 52 rows"],
  },
];

export function makeQuestion(text: string, extra: Partial<Message> = {}): Message {
  return message.parse({
    id: uuid(501),
    role: "user",
    parts: [{ kind: "text", index: 0, tables: [], text }],
    has_hidden_parts: false,
    created_at: "2026-12-18T12:00:00Z",
    ...extra,
  });
}

export function makeAnswer(extra: Partial<Message> = {}): Message {
  return makeQuestion("", { id: uuid(502), role: "assistant", parts: answerParts, ...extra });
}

export function makeConversation(extra: Partial<Conversation> = {}): Conversation {
  return conversation.parse({
    id: uuid(500),
    title: "Shilling vs dollar this year",
    updated_at: "2026-12-18T12:00:00Z",
    messages: [makeQuestion("How has the shilling moved this year?"), makeAnswer()],
    ...extra,
  });
}
