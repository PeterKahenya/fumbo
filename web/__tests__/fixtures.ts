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
import { file, type StoredFile } from "@/lib/types/files";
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
