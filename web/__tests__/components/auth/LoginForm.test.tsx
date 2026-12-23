import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { LoginForm } from "@/components/auth/LoginForm";
import { login } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { goTo } from "@/lib/utils/navigate";
import { makeSignedInUser } from "../../fixtures";

vi.mock("@/lib/api/auth");
vi.mock("@/lib/utils/navigate");

beforeEach(() => vi.clearAllMocks());

async function fillIn(email: string, password: string): Promise<void> {
  if (email) await userEvent.type(screen.getByLabelText("Email"), email);
  if (password) await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

test("both fields are needed, and each says so", async () => {
  render(<LoginForm canSignUp={false} />);
  await fillIn("", "");
  expect(screen.getByLabelText("Email")).toBeInvalid();
  expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email.");
  expect(screen.getByLabelText("Password")).toHaveAccessibleDescription("Enter your password.");
  expect(login).not.toHaveBeenCalled();
});

test("signing in leads home", async () => {
  vi.mocked(login).mockResolvedValue(makeSignedInUser("admin"));
  render(<LoginForm canSignUp={false} />);
  await fillIn("amina@example.com", "a long password");
  expect(login).toHaveBeenCalledWith("amina@example.com", "a long password");
  expect(goTo).toHaveBeenCalledWith("/");
});

test("a temporary password leads to choosing another", async () => {
  vi.mocked(login).mockResolvedValue(makeSignedInUser("admin", { must_change_password: true }));
  render(<LoginForm canSignUp={false} />);
  await fillIn("amina@example.com", "a long password");
  expect(goTo).toHaveBeenCalledWith("/change-password");
});

test("the button can't be pressed twice", async () => {
  vi.mocked(login).mockReturnValue(new Promise(() => {}));
  render(<LoginForm canSignUp={false} />);
  await fillIn("amina@example.com", "a long password");
  expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled();
});

test("the service's message is shown as it is", async () => {
  vi.mocked(login).mockRejectedValue(
    new ApiError(429, "too_many_attempts", "Too many attempts. Try again in 12 minutes."),
  );
  render(<LoginForm canSignUp={false} />);
  await fillIn("amina@example.com", "wrong");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Too many attempts. Try again in 12 minutes.",
  );
  expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
});

test("making an account is offered only when sign-up is open", () => {
  const { rerender } = render(<LoginForm canSignUp />);
  expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute(
    "href",
    "/signup",
  );
  rerender(<LoginForm canSignUp={false} />);
  expect(screen.queryByRole("link", { name: "Create an account" })).not.toBeInTheDocument();
  expect(screen.getByText("Need an account? Ask your Fumbo superuser to add you.")).toBeVisible();
});

test("a form sent before the page is ready keeps the password out of the address", () => {
  const { container } = render(<LoginForm canSignUp={false} />);
  expect(container.querySelector("form")).toHaveAttribute("method", "post");
});
