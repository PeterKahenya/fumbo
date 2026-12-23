import { expect, test } from "@playwright/test";
import { ADMIN, expectNoStoredNames, expectPlainText, signIn, startOneOff } from "./support";

test.beforeEach(({ page }) => signIn(page, ADMIN));

test("a one-off task runs right away, and is in the list of runs", async ({ page }) => {
  await startOneOff(page, "County notices");
  await expect(page.getByText("There is nothing new in this source.").first()).toBeVisible();
  await expectPlainText(page);

  await page.goto("/runs");
  const run = page.getByRole("row", { name: /County notices/ });
  await expect(run).toContainText("#1");
  await expect(run).toContainText("Completed");
});

test("a run is followed live, also after a reload, until its summary", async ({ page }) => {
  await startOneOff(page, "New currencies");
  const log = page.getByRole("log", { name: "Log" });
  await expect(page.getByRole("list", { name: "Plan" })).toContainText("Store the currencies");
  await expect(log).toContainText("The first one is the Rwandan franc.");

  await page.reload();
  await expect(log).toContainText("The first one is the Rwandan franc.");
  await expect(log).toContainText("Next is the Burundian franc.");
  await expectNoStoredNames(page);

  await expect(page.getByText("What changed, table by table")).toBeVisible();
  await expect(page.getByText("Both currencies are stored.").first()).toBeVisible();
});

test("a run is cancelled while it goes", async ({ page }) => {
  await startOneOff(page, "A very long list");
  await expect(page.getByText("I'm on page 1 of the list.").first()).toBeVisible();
  await page.getByRole("button", { name: "Cancel run" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel run" }).click();
  await expect(page.getByText(/^Cancelled by Brian Otieno/)).toBeVisible();
});

test("a run is cancelled while it waits, and what it asked for is dropped", async ({ page }) => {
  await startOneOff(page, "Livestock by county, later");
  await expect(page.getByText("1 change needs your decision")).toBeVisible();
  await page.getByRole("button", { name: "Cancel run" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("The changes waiting for approval are dropped.");
  await dialog.getByRole("button", { name: "Cancel run" }).click();
  await expect(page.getByText(/^Cancelled by Brian Otieno/)).toBeVisible();
});

test("a run that failed says why, and can be run again", async ({ page }) => {
  await startOneOff(page, "A broken workbook", {
    name: "broken.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("This isn't a workbook."),
  });
  await expect(page.getByText("Failed").first()).toBeVisible();
  await expectPlainText(page);
  await page.getByRole("button", { name: "Re-run" }).click();
  await expect(page.getByText(/Run #2/).first()).toBeVisible();
});
