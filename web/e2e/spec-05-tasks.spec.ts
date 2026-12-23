import { expect, test } from "@playwright/test";
import { ADMIN, choose, dropFile, expectPlainText, send, signIn } from "./support";

test.beforeEach(({ page }) => signIn(page, ADMIN));

test("a task is created with a schedule, changed and deleted", async ({ page }) => {
  await page.goto("/tasks/new");
  await page.getByLabel("Name", { exact: true }).fill("Tea auction prices");
  await choose(page, /^A web page/);
  await page.getByRole("textbox", { name: "Web address" }).fill("https://www.example.com/tea");
  await choose(page, /^On a schedule/);
  await choose(page, "Daily");
  await expect(page.getByRole("complementary", { name: "In plain words" })).toContainText(/day/);
  await page.getByRole("button", { name: "Create task" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Tea auction prices" })).toBeVisible();
  await expect(page.getByText(/^Next: /)).toBeVisible();
  await expectPlainText(page);

  await page.getByRole("button", { name: "Edit" }).click();
  await choose(page, "Monthly");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Task saved.")).toBeVisible();
  await expect(page.getByText(/month/i).first()).toBeVisible();

  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete task" }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("link", { name: "CBK weekly bulletin" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Tea auction prices" })).toHaveCount(0);
});

test("a file that arrives starts its task, and one that nothing reads is said", async ({
  page,
}) => {
  await send(page, "PATCH", "/settings", { watch_interval_seconds: 15 });
  await page.goto("/tasks/new");
  await page.getByLabel("Name", { exact: true }).fill("Weather stations");
  await choose(page, /^Files that arrive/);
  await page.getByLabel("Which files").fill("weather/*.csv");
  await page.getByRole("button", { name: "Create task" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Weather stations" })).toBeVisible();

  await dropFile("weather/november.csv");
  await dropFile("holiday-plans.csv");

  // A file is picked up once two looks in a row find it the same.
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("table").getByText("Completed")).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 80_000 });

  await page.goto("/tasks");
  const file = page.getByRole("region", { name: /matches no task/ });
  await expect(file).toContainText("holiday-plans.csv");
  await file.getByRole("button", { name: "Ignore" }).click();
  await expect(file).toHaveCount(0);
});
