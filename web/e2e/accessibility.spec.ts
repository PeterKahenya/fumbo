import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { ADMIN, send, signIn, SUPERUSER } from "./support";

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const SCREENS = [
  "/",
  "/visualize",
  "/dashboards",
  "/interact",
  "/tasks",
  "/tasks/new",
  "/runs",
  "/approvals",
  "/access",
  "/settings",
  "/users",
];

for (const address of ["/login", ...SCREENS]) {
  test(`${address} can be used by everyone`, async ({ page }) => {
    if (address !== "/login") await signIn(page, SUPERUSER);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(address);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
    expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
  });
}

test("a table and a run can be used by everyone", async ({ page }) => {
  await signIn(page, ADMIN);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const { tables } = await (await send(page, "GET", "/catalogue")).json();
  const { runs } = await (await send(page, "GET", "/runs")).json();
  const table = tables.find(({ title }: { title: string }) => title === "Exchange rates");
  for (const address of [`/visualize/${table.id}`, `/runs/${runs.at(-1).id}`]) {
    await page.goto(address);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
    expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
  }
});
