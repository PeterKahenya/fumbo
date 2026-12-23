import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { SignUpForm } from "@/components/auth/SignUpForm";
import { signUp } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { goTo } from "@/lib/utils/navigate";
import { makeSignedInUser } from "../../fixtures";

vi.mock("@/lib/api/auth");
vi.mock("@/lib/utils/navigate");

beforeEach(() => vi.clearAllMocks());

async function fillIn(password: string): Promise<void> {
  await userEvent.type(screen.getByLabelText("Full name"), "Grace Njeri");
  await userEvent.type(screen.getByLabelText("Work email"), "grace@example.com");
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Create account" }));
}

test("a new account leads home", async () => {
  vi.mocked(signUp).mockResolvedValue(makeSignedInUser("explorer"));
  render(<SignUpForm />);
  await fillIn("a long password");
  expect(signUp).toHaveBeenCalledWith({
    name: "Grace Njeri",
    email: "grace@example.com",
    password: "a long password",
  });
  expect(goTo).toHaveBeenCalledWith("/");
});

test("a short password says how long it has to be", async () => {
  render(<SignUpForm />);
  await fillIn("short");
  expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(
    expect.stringContaining("Use at least 12 characters."),
  );
  expect(signUp).not.toHaveBeenCalled();
});

test("what the service finds wrong is shown at its field", async () => {
  vi.mocked(signUp).mockRejectedValue(
    new ApiError(409, "email_taken", "Someone already uses that email."),
  );
  render(<SignUpForm />);
  await fillIn("a long password");
  expect(await screen.findByRole("alert")).toHaveTextContent("Someone already uses that email.");
});

test("a form sent before the page is ready keeps passwords out of the address", () => {
  const { container } = render(<SignUpForm />);
  expect(container.querySelector("form")).toHaveAttribute("method", "post");
});
