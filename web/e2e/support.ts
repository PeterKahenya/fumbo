/** What the journeys share: who signs in, what they upload, and what no screen may show. */

import { randomUUID } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { expect, type APIResponse, type Locator, type Page } from "@playwright/test";

/** The people of the seed world (`service/seed.py`). */
export const SUPERUSER = "amina.wanjiru@example.com";
export const ADMIN = "brian.otieno@example.com";
/** She can also see Domestic debt. */
export const GRANTED_EXPLORER = "cynthia.mwangi@example.com";
export const EXPLORER = "daudi.kiptoo@example.com";

/** Everyone's password in this stack. `make e2e-stack` makes up a new one each time. */
export const PASSWORD = process.env.E2E_PASSWORD ?? "";
if (!PASSWORD) throw new Error("Run the browser tests with `make e2e-stack e2e`.");

const ORIGIN = process.env.E2E_BASE_URL ?? "http://localhost:3200";
const FILES = process.env.E2E_FILES ?? "../.data/e2e";
const STORED_NAMES =
  /exchange_rates|treasury_bill_auctions|domestic_debt|observation_date|kes_per_unit|auction_date|tenor_days|average_rate|amount_accepted|amount_outstanding|settled_in|_run_id|_row_id|_source_section/;
const NOT_WORDS = /\bnull\b|\bundefined\b|\bNaN\b|\[object Object\]|\bSQL\b|Traceback|\n\s+at \w/;

/** Send a request as the page's own would be, with the session of whoever is signed in. */
export async function send(
  page: Page,
  method: "GET" | "POST" | "PATCH",
  address: string,
  data?: unknown,
): Promise<APIResponse> {
  const response = await page.request.fetch(`/api${address}`, {
    method,
    data,
    headers: { Origin: ORIGIN },
  });
  expect(response.ok(), `${method} ${address}: ${response.status()}`).toBe(true);
  return response;
}

/** Sign in without the form, which has a journey of its own. */
export async function signIn(page: Page, email: string, password = PASSWORD): Promise<void> {
  await send(page, "POST", "/auth/login", { email, password });
}

/** Sign in through the form. */
export async function signInByHand(page: Page, email: string, password = PASSWORD): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** A file to upload. Each has something of its own, as Fumbo passes over what it has read. */
export const spreadsheet = (name: string): { name: string; mimeType: string; buffer: Buffer } => ({
  name,
  mimeType: "text/csv",
  buffer: Buffer.from(`Item,Value\nOne,1\n${randomUUID()},2\n`),
});

/** Pick one of several choices by its label, as people do: the round button itself isn't drawn. */
export function choose(within: Page | Locator, name: string | RegExp): Promise<void> {
  const page = "goto" in within ? within : within.page();
  const button = page.getByRole("radio", { name });
  return within.locator("label").filter({ has: button }).click();
}

/** Create a task that reads a file once, right away, and open its first run.
 *
 * No two tasks have the same name. A script answers every name that starts with its own.
 */
export async function startOneOff(
  page: Page,
  name: string,
  file: Parameters<ReturnType<Page["locator"]>["setInputFiles"]>[0] = spreadsheet("figures.csv"),
): Promise<void> {
  await page.goto("/tasks/new");
  await page.getByLabel("Name", { exact: true }).fill(name);
  await choose(page, /^A file/);
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.getByText(/^Drop a file here to replace it/)).toBeVisible();
  await page.getByRole("button", { name: "Create task" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await page.getByRole("link", { name: /#1/ }).first().click();
  await expect(page).toHaveURL(/\/runs\//);
}

/** Put a file into the folder that Fumbo watches. */
export async function dropFile(name: string): Promise<void> {
  const place = path.join(FILES, "watched", name);
  await mkdir(path.dirname(place), { recursive: true });
  await writeFile(place, spreadsheet(name).buffer);
}

/** Check that no table or column is called by its stored name. */
export async function expectNoStoredNames(page: Page): Promise<void> {
  expect(await page.locator("body").innerText()).not.toMatch(STORED_NAMES);
}

/** Check that nothing is written the way programs write it. */
export async function expectPlainText(page: Page): Promise<void> {
  expect(await page.locator("body").innerText()).not.toMatch(NOT_WORDS);
}
