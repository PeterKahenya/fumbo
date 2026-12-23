import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Page } from "@/components/shell/Page";
import { renderAs } from "../../render";

test("every page offers search and a way to ask, and admins the bell", () => {
  const page = (
    <Page crumbs={[{ label: "Home" }]} title="Home">
      Hello
    </Page>
  );
  const { unmount } = renderAs("explorer", page);
  expect(screen.getByRole("combobox", { name: "Search" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Ask" })).toHaveAttribute("href", "/interact");
  expect(screen.queryByRole("button", { name: /^Notifications/ })).not.toBeInTheDocument();
  unmount();
  renderAs("admin", page);
  expect(screen.getByRole("button", { name: /^Notifications/ })).toBeVisible();
});
