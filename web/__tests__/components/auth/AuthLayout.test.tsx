import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { AuthLayout } from "@/components/auth/AuthLayout";

test("the theme can be changed before signing in", () => {
  render(<AuthLayout>A form</AuthLayout>);
  expect(screen.getByRole("button", { name: "Use light theme" })).toBeVisible();
});
