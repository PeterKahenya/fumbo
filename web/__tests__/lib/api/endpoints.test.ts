import type { AxiosAdapter } from "axios";
import { beforeEach, expect, test, vi } from "vitest";
import * as approvals from "@/lib/api/approvals";
import * as auth from "@/lib/api/auth";
import { client } from "@/lib/api/client";
import * as files from "@/lib/api/files";
import * as notifications from "@/lib/api/notifications";
import * as rollbacks from "@/lib/api/rollbacks";
import * as runs from "@/lib/api/runs";
import * as settings from "@/lib/api/settings";
import * as tasks from "@/lib/api/tasks";
import * as users from "@/lib/api/users";
import { approvalSummary } from "@/lib/types/approvals";
import {
  makeApproval,
  makeEvents,
  makeFile,
  makeListedRun,
  makeNotification,
  makeRollback,
  makeRun,
  makeSettings,
  makeSignedInUser,
  makeTask,
  makeUser,
  uuid,
} from "../../fixtures";

vi.unmock("@/lib/api/notifications"); // the setup file puts it out of the way of the pages

/** The last request: its method, its path with any query, and its body. */
let asked: [string, string, unknown];
let answer: unknown;

beforeEach(() => {
  const adapter: AxiosAdapter = async (config) => {
    const body: unknown = typeof config.data === "string" ? JSON.parse(config.data) : config.data;
    asked = [config.method!, client.getUri(config).replace("/api", ""), body];
    return { status: 200, data: answer, statusText: "", headers: {}, config };
  };
  client.defaults.adapter = adapter;
});

const me = makeSignedInUser("admin");
const person = makeUser();
const password = { user: person, temporary_password: "tide-mango-4821" };
const change = { email_on_run_failed: false };
const newTask = {
  name: "Bulletin",
  description: "",
  source: "web_page",
  source_url: "https://example.com",
  trigger: "one_off",
  special_instructions: "",
} as const;
const document = new File(["a,b"], "a & b.csv");
const runPage = { runs: [makeListedRun()], counts: { completed: 3 }, next: null };
const approvalPage = {
  approvals: [approvalSummary.parse(makeApproval())],
  next: uuid(90),
};
const notificationPage = { notifications: [makeNotification()], next: null };
const eventPage = { events: makeEvents(["status", { status: "running" }]), next: null };

test.each<[string, () => Promise<unknown>, unknown, unknown, [string, string, unknown?]]>([
  [
    "login",
    () => auth.login("a@b.c", "x"),
    me,
    me,
    ["post", "/auth/login", { email: "a@b.c", password: "x" }],
  ],
  [
    "signUp",
    () => auth.signUp({ name: "A", email: "a@b.c", password: "x" }),
    me,
    me,
    ["post", "/auth/signup", { name: "A", email: "a@b.c", password: "x" }],
  ],
  [
    "changePassword",
    () => auth.changePassword("old", "new"),
    me,
    me,
    ["post", "/auth/password", { current_password: "old", new_password: "new" }],
  ],
  ["logout", () => auth.logout(), "", undefined, ["post", "/auth/logout"]],
  ["getUsers", () => users.getUsers(), { users: [person] }, [person], ["get", "/users"]],
  [
    "addUser",
    () => users.addUser({ name: "A", email: "a@b.c", role: "admin" }),
    password,
    password,
    ["post", "/users", { name: "A", email: "a@b.c", role: "admin" }],
  ],
  [
    "changeUser",
    () => users.changeUser(uuid(2), { is_active: false }),
    person,
    person,
    ["patch", `/users/${uuid(2)}`, { is_active: false }],
  ],
  [
    "resetPassword",
    () => users.resetPassword(uuid(2)),
    password,
    password,
    ["post", `/users/${uuid(2)}/password-reset`],
  ],
  [
    "getSettings",
    () => settings.getSettings(),
    makeSettings(),
    makeSettings(),
    ["get", "/settings"],
  ],
  [
    "changeSettings",
    () => settings.changeSettings(change),
    makeSettings(change),
    makeSettings(change),
    ["patch", "/settings", change],
  ],
  [
    "completeSetup",
    () => settings.completeSetup(),
    makeSettings(),
    makeSettings(),
    ["post", "/setup/complete"],
  ],
  ["getTasks", () => tasks.getTasks(), { tasks: [] }, [], ["get", "/tasks"]],
  ["getTask", () => tasks.getTask(uuid(50)), makeTask(), makeTask(), ["get", `/tasks/${uuid(50)}`]],
  [
    "createTask",
    () => tasks.createTask(newTask),
    makeTask(),
    makeTask(),
    ["post", "/tasks", newTask],
  ],
  [
    "changeTask",
    () => tasks.changeTask(uuid(50), { is_enabled: false }),
    makeTask(),
    makeTask(),
    ["patch", `/tasks/${uuid(50)}`, { is_enabled: false }],
  ],
  ["deleteTask", () => tasks.deleteTask(uuid(50)), "", undefined, ["delete", `/tasks/${uuid(50)}`]],
  [
    "runTask",
    () => tasks.runTask(uuid(50)),
    makeRun(),
    makeRun(),
    ["post", `/tasks/${uuid(50)}/runs`],
  ],
  [
    "uploadFile",
    () => files.uploadFile(document, () => {}),
    makeFile(),
    makeFile(),
    ["post", "/files?name=a+%26+b.csv", document],
  ],
  [
    "getUnhandledFiles",
    () => files.getUnhandledFiles(),
    { files: [makeFile()] },
    [makeFile()],
    ["get", "/files?status=unhandled"],
  ],
  [
    "ignoreFile",
    () => files.ignoreFile(uuid(70)),
    makeFile(),
    makeFile(),
    ["patch", `/files/${uuid(70)}`, { status: "ignored" }],
  ],
  [
    "getNotifications",
    () => notifications.getNotifications(),
    notificationPage,
    notificationPage,
    ["get", "/notifications?limit=20"],
  ],
  [
    "getUnreadCount",
    () => notifications.getUnreadCount(),
    { unread: 3 },
    3,
    ["get", "/notifications/unread-count"],
  ],
  [
    "markRead",
    () => notifications.markRead(uuid(80)),
    makeNotification(),
    undefined,
    ["post", `/notifications/${uuid(80)}/read`],
  ],
  [
    "getRuns",
    () => runs.getRuns({ taskId: uuid(50), statuses: ["failed", "running"], before: uuid(148) }),
    runPage,
    runPage,
    ["get", `/runs?task_id=${uuid(50)}&status=failed&status=running&before=${uuid(148)}&limit=30`],
  ],
  ["getRun", () => runs.getRun(uuid(148)), makeRun(), makeRun(), ["get", `/runs/${uuid(148)}`]],
  [
    "getRunEvents",
    () => runs.getRunEvents(uuid(148)),
    eventPage,
    eventPage.events,
    ["get", `/runs/${uuid(148)}/events?after=0`],
  ],
  [
    "cancelRun",
    () => runs.cancelRun(uuid(148)),
    makeRun(),
    makeRun(),
    ["post", `/runs/${uuid(148)}/cancel`],
  ],
  [
    "rerun",
    () => runs.rerun(uuid(148)),
    makeRun(),
    makeRun(),
    ["post", `/runs/${uuid(148)}/rerun`],
  ],
  [
    "getStoredRows",
    () => runs.getStoredRows(uuid(148)),
    { tables: [] },
    [],
    ["get", `/runs/${uuid(148)}/rows?limit=5`],
  ],
  [
    "getApprovals",
    () => approvals.getApprovals(uuid(91)),
    approvalPage,
    approvalPage,
    ["get", `/approvals?before=${uuid(91)}`],
  ],
  [
    "getApproval",
    () => approvals.getApproval(uuid(90)),
    makeApproval(),
    makeApproval(),
    ["get", `/approvals/${uuid(90)}`],
  ],
  [
    "decide",
    () => approvals.decide(uuid(90), uuid(91), { decision: "feedback", message: "Only USD" }),
    makeApproval(),
    makeApproval(),
    [
      "post",
      `/approvals/${uuid(90)}/decisions`,
      { operation_id: uuid(91), decision: "feedback", message: "Only USD" },
    ],
  ],
  [
    "planRollback",
    () => rollbacks.planRollback(uuid(148)),
    makeRollback(),
    makeRollback(),
    ["post", `/runs/${uuid(148)}/rollbacks`],
  ],
  [
    "getRollback",
    () => rollbacks.getRollback(uuid(95)),
    makeRollback(),
    makeRollback(),
    ["get", `/rollbacks/${uuid(95)}`],
  ],
  [
    "confirmRollback",
    () => rollbacks.confirmRollback(uuid(95), "abc"),
    makeRollback(),
    makeRollback(),
    ["post", `/rollbacks/${uuid(95)}/confirm`, { plan_digest: "abc" }],
  ],
  [
    "cancelRollback",
    () => rollbacks.cancelRollback(uuid(95)),
    makeRollback(),
    makeRollback(),
    ["post", `/rollbacks/${uuid(95)}/cancel`],
  ],
])("%s asks the service for what it says", async (_, call, given, expected, request) => {
  answer = given;
  await expect(call()).resolves.toEqual(expected);
  expect(asked).toEqual([request[0], request[1], request[2]]);
});

test("a long log is read to its end", async () => {
  const [first, second] = makeEvents(["status", { status: "running" }], ["summary", {}]);
  const pages = [
    { events: [first], next: 1 },
    { events: [second], next: null },
  ];
  const urls: string[] = [];
  client.defaults.adapter = async (config) => {
    urls.push(client.getUri(config));
    return { status: 200, data: pages.shift(), statusText: "", headers: {}, config };
  };
  await expect(runs.getRunEvents(uuid(148))).resolves.toHaveLength(2);
  expect(urls[1]).toMatch(/after=1$/);
});
