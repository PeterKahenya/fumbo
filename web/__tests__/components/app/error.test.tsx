import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import ErrorPage from "@/app/error";

test("a page that breaks says so in plain words, and can be tried again", async () => {
  const reset = vi.fn();
  render(<ErrorPage error={new Error("Cannot read properties of undefined")} reset={reset} />);
  expect(screen.getByRole("heading", { name: "This page couldn't be shown" })).toBeVisible();
  expect(screen.queryByText(/undefined/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(reset).toHaveBeenCalled();
});
