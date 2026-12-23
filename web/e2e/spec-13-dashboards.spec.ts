import { expect, test } from "@playwright/test";
import {
  ADMIN,
  EXPLORER,
  expectNoStoredNames,
  GRANTED_EXPLORER,
  signIn,
  signInByHand,
} from "./support";

test("a dashboard is found the way it was left", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1800 }); // so that all of it can be dragged
  await signIn(page, GRANTED_EXPLORER);
  await page.goto("/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("My rates");
  await page.getByRole("dialog").getByRole("button", { name: "Create dashboard" }).click();
  await page.getByRole("button", { name: "Add charts and tables" }).click();
  await page.getByRole("button", { name: "Add a chart or table" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Data table").selectOption({ label: "Exchange rates" });
  await dialog.getByText("KES per unit by currency").click();
  await dialog.getByText("All its rows").click();
  await dialog.getByRole("button", { name: "Add 2 views" }).click();
  await expect(dialog).toHaveCount(0);

  const chart = page.getByRole("button", { name: /^Move KES per unit by currency/ });
  const widget = page.locator(".react-grid-item").filter({ has: chart });
  const height = async () => (await widget.boundingBox())!.height;
  const before = await height();
  await chart.focus();
  for (let times = 0; times < 3; times++) await page.keyboard.press("Shift+ArrowDown");
  await expect.poll(height).toBeGreaterThan(before);

  const table = page.getByRole("button", { name: /^Move Exchange rates/ });
  await table.hover();
  await page.mouse.down();
  const top = (await chart.boundingBox())!;
  await page.mouse.move(top.x, top.y, { steps: 20 });
  await page.mouse.up();
  const isTableFirst = async () => (await table.boundingBox())!.y < (await chart.boundingBox())!.y;
  await expect.poll(isTableFirst).toBe(true);
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Layout saved.")).toBeVisible();
  const address = page.url();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await signInByHand(page, GRANTED_EXPLORER);
  await expect(page.getByRole("heading", { level: 1, name: /Cynthia/ })).toBeVisible();
  await page.goto(address);
  await page.getByRole("button", { name: "Edit layout" }).click();
  await expect(chart).toBeVisible();
  await expect.poll(height).toBeGreaterThan(before);
  await expect.poll(isTableFirst).toBe(true);
  await expectNoStoredNames(page);
});

test("a shared dashboard leaves out what someone can't see", async ({ page, browser }) => {
  await signIn(page, ADMIN);
  await page.goto("/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("Weekly figures");
  await page.getByRole("dialog").getByRole("button", { name: "Create dashboard" }).click();
  await page.getByRole("button", { name: "Add charts and tables" }).click();
  for (const table of ["Domestic debt", "Treasury bill auctions"]) {
    await page.getByRole("button", { name: "Add a chart or table" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Data table").selectOption({ label: table });
    await dialog.getByText("All its rows").click();
    await dialog.getByRole("button", { name: "Add 1 view" }).click();
    await expect(dialog).toHaveCount(0);
  }
  await page.getByRole("switch", { name: "Shared" }).click();
  await expect(page.getByText(/^Shared\. Everyone sees it/)).toBeVisible();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await signIn(theirs, EXPLORER);
  await theirs.goto("/dashboards");
  await theirs.getByRole("link", { name: /Weekly figures/ }).click();
  await expect(theirs.getByRole("grid", { name: "Treasury bill auctions" })).toBeVisible();
  await expect(theirs.getByText("1 widget isn't shown")).toBeVisible();
  await expect(theirs.getByText("Domestic debt")).toHaveCount(0);
  await expect(theirs.getByRole("button", { name: "Edit layout" })).toHaveCount(0);
  await context.close();
});
