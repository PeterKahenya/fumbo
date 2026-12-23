import type { AxiosAdapter } from "axios";
import { beforeEach, expect, test } from "vitest";
import * as auth from "@/lib/api/auth";
import { client } from "@/lib/api/client";
import * as settings from "@/lib/api/settings";
import * as users from "@/lib/api/users";
import { makeSettings, makeSignedInUser, makeUser, uuid } from "../../fixtures";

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
])("%s asks the service for what it says", async (_, call, given, expected, request) => {
  answer = given;
  await expect(call()).resolves.toEqual(expected);
  expect(asked).toEqual([request[0], request[1], request[2]]);
});
