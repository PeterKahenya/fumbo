import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { ADMIN, send, signIn, SUPERUSER } from "./support";

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const THEMES = ["dark", "light"];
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

/** Choose a theme as the button does, before any page is opened. */
async function useTheme(page: Page, theme: string, baseURL = ""): Promise<void> {
  await page.context().addCookies([{ name: "fumbo_theme", value: theme, url: baseURL }]);
}

async function expectAccessible(page: Page, address: string): Promise<void> {
  await page.goto(address);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
  expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
}

for (const theme of THEMES) {
  for (const address of ["/login", ...SCREENS]) {
    test(`${address} can be used by everyone in the ${theme} theme`, async ({ page, baseURL }) => {
      await useTheme(page, theme, baseURL);
      if (address !== "/login") await signIn(page, SUPERUSER);
      await page.emulateMedia({ reducedMotion: "reduce" });
      await expectAccessible(page, address);
    });
  }

  test(`a table and a run can be used by everyone in the ${theme} theme`, async ({
    page,
    baseURL,
  }) => {
    await useTheme(page, theme, baseURL);
    await signIn(page, ADMIN);
    await page.emulateMedia({ reducedMotion: "reduce" });
    const { tables } = await (await send(page, "GET", "/catalogue")).json();
    const { runs } = await (await send(page, "GET", "/runs")).json();
    const table = tables.find(({ title }: { title: string }) => title === "Exchange rates");
    for (const address of [`/visualize/${table.id}`, `/runs/${runs.at(-1).id}`]) {
      await expectAccessible(page, address);
    }
  });
}
