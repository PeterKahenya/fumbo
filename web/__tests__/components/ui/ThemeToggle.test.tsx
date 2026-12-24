import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { afterEach, expect, test } from "vitest";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { ThemeProvider } from "@/lib/providers/ThemeProvider";

afterEach(() => {
  delete document.documentElement.dataset.theme;
  document.cookie = "fumbo_theme=; Max-Age=0; Path=/";
});

const button = (name: string) => screen.getByRole("button", { name });

test("while the page is dark it offers the light theme", () => {
  render(<ThemeToggle />);
  expect(button("Use light theme")).toBeVisible();
});

test("choosing the other theme changes the page, keeps the choice and offers the way back", async () => {
  render(<ThemeToggle />);
  await userEvent.click(button("Use light theme"));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(document.cookie).toContain("fumbo_theme=light");

  await userEvent.click(button("Use dark theme"));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(document.cookie).toContain("fumbo_theme=dark");
  expect(button("Use light theme")).toBeVisible();
});

test("two buttons on one page stay in step", async () => {
  render(
    <>
      <ThemeToggle />
      <ThemeToggle />
    </>,
  );
  await userEvent.click(screen.getAllByRole("button", { name: "Use light theme" })[0]!);
  expect(screen.getAllByRole("button", { name: "Use dark theme" })).toHaveLength(2);
});

test("the browser's own bar takes the colour of the page", async () => {
  render(
    <ThemeProvider served="dark">
      <ThemeToggle />
    </ThemeProvider>,
  );
  const bar = () => document.querySelector('meta[name="theme-color"]');
  expect(bar()).toHaveAttribute("content", "#0B0B0B");
  await userEvent.click(button("Use light theme"));
  expect(bar()).toHaveAttribute("content", "#F4F4F4");
});

test("the server already draws the button for the theme it serves", () => {
  const html = renderToString(
    <ThemeProvider served="light">
      <ThemeToggle />
    </ThemeProvider>,
  );
  expect(html).toContain('aria-label="Use dark theme"');
});
