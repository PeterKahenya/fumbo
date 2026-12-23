import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { ChangePasswordForm } from "@/components/auth/ChangePasswordForm";
import { changePassword } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { goTo } from "@/lib/utils/navigate";
import { makeSignedInUser } from "../../fixtures";

vi.mock("@/lib/api/auth");
vi.mock("@/lib/utils/navigate");

beforeEach(() => vi.clearAllMocks());

async function fillIn(current: string, chosen: string, again: string): Promise<void> {
  await userEvent.type(screen.getByLabelText("Temporary password"), current);
  await userEvent.type(screen.getByLabelText("New password"), chosen);
  await userEvent.type(screen.getByLabelText("Type it again"), again);
  await userEvent.click(screen.getByRole("button", { name: "Save and continue" }));
}

test("choosing a password leads home", async () => {
  vi.mocked(changePassword).mockResolvedValue(makeSignedInUser("explorer"));
  render(<ChangePasswordForm isTemporary />);
  await fillIn("tide-mango-4821", "my own password", "my own password");
  expect(changePassword).toHaveBeenCalledWith("tide-mango-4821", "my own password");
  expect(goTo).toHaveBeenCalledWith("/");
});

test("each rule says whether it's met", async () => {
  render(<ChangePasswordForm isTemporary />);
  expect(screen.getByText("At least 12 characters").closest("li")).toHaveTextContent("Not yet");
  await userEvent.type(screen.getByLabelText("New password"), "my own password");
  expect(screen.getByText("At least 12 characters").closest("li")).toHaveTextContent("Done");
  expect(screen.getByText("Both the same").closest("li")).toHaveTextContent("Not yet");
  await userEvent.type(screen.getByLabelText("Type it again"), "my own password");
  expect(screen.getByText("Both the same").closest("li")).toHaveTextContent("Done");
});

test("two different passwords aren't sent", async () => {
  render(<ChangePasswordForm isTemporary />);
  await fillIn("tide-mango-4821", "my own password", "my own passwrod");
  expect(screen.getByLabelText("Type it again")).toHaveAccessibleDescription(
    "This isn't the same as the new password.",
  );
  expect(changePassword).not.toHaveBeenCalled();
});

test("a wrong temporary password says so at its field", async () => {
  vi.mocked(changePassword).mockRejectedValue(
    new ApiError(422, "invalid", "Some of what you entered needs fixing.", {
      current_password: "That isn't your current password.",
    }),
  );
  render(<ChangePasswordForm isTemporary />);
  await fillIn("wrong", "my own password", "my own password");
  expect(screen.getByLabelText("Temporary password")).toHaveAccessibleDescription(
    "That isn't your current password.",
  );
});

test("someone who chose their own password before is asked for that one", () => {
  render(<ChangePasswordForm isTemporary={false} />);
  expect(screen.getByLabelText("Current password")).toBeVisible();
});

test("a form sent before the page is ready keeps passwords out of the address", () => {
  const { container } = render(<ChangePasswordForm isTemporary />);
  expect(container.querySelector("form")).toHaveAttribute("method", "post");
});
