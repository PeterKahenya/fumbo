import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { UsersScreen } from "@/components/users/UsersScreen";
import { getAccess } from "@/lib/api/access";
import { getTables } from "@/lib/api/catalogue";
import { ApiError } from "@/lib/api/client";
import { getSettings } from "@/lib/api/settings";
import { addUser, changeUser, getUsers, resetPassword } from "@/lib/api/users";
import { makeSettings, makeUser, uuid, makeExplorer, makeTable } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/users");
vi.mock("@/lib/api/settings");
vi.mock("@/lib/api/access");
vi.mock("@/lib/api/catalogue");
vi.mock("next/navigation", () => ({ usePathname: () => "/users", useRouter: () => ({}) }));

const amina = makeUser({
  id: uuid(1),
  name: "Amina Wanjiru",
  email: "amina.wanjiru@example.com",
  role: "superuser",
});
const brian = makeUser();
const lucy = makeUser({
  id: uuid(3),
  name: "Lucy Chebet",
  email: "lucy.chebet@example.com",
  role: "explorer",
  must_change_password: true,
  last_login_at: null,
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getAccess).mockResolvedValue([makeExplorer({ id: uuid(3) })]);
  vi.mocked(getTables).mockResolvedValue([
    makeTable(),
    makeTable({ id: uuid(220), visibility: "granted" }),
  ]);
  vi.mocked(getUsers).mockResolvedValue([amina, brian, lucy]);
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
});

const rowOf = async (name: string) =>
  within((await screen.findByRole("rowheader", { name: new RegExp(name) })).closest("tr")!);

test("everyone is listed with their role, status and last sign-in", async () => {
  renderAs("superuser", <UsersScreen />);
  const row = await rowOf("Lucy Chebet");
  expect(row.getByText("lucy.chebet@example.com")).toBeVisible();
  expect(row.getByRole("combobox", { name: "Role for Lucy Chebet" })).toHaveValue("explorer");
  expect(row.getByText("Must choose a password")).toBeVisible();
  expect(row.getByText("Never")).toBeVisible();
});

test("the superuser's own role and account can't be changed", async () => {
  renderAs("superuser", <UsersScreen />);
  const row = await rowOf("Amina Wanjiru");
  expect(row.getByText("Superuser")).toBeVisible();
  expect(row.queryByRole("combobox")).not.toBeInTheDocument();
  expect(row.queryByRole("button", { name: /Deactivate/ })).not.toBeInTheDocument();
});

test("a new user's temporary password is shown once, with the words that it won't be again", async () => {
  userEvent.setup(); // gives the page a clipboard
  vi.mocked(addUser).mockResolvedValue({ user: lucy, temporary_password: "tide-mango-4821" });
  renderAs("superuser", <UsersScreen />);
  await rowOf("Brian Otieno");
  await userEvent.click(screen.getByRole("button", { name: "Add user" }));
  const dialog = within(screen.getByRole("dialog", { name: "Add a user" }));
  await userEvent.type(dialog.getByLabelText("Full name"), "Lucy Chebet");
  await userEvent.type(dialog.getByLabelText("Email"), "lucy.chebet@example.com");
  await userEvent.click(dialog.getByRole("radio", { name: /Explorer/ }));
  await userEvent.click(dialog.getByRole("button", { name: "Add user" }));
  expect(addUser).toHaveBeenCalledWith({
    name: "Lucy Chebet",
    email: "lucy.chebet@example.com",
    role: "explorer",
  });
  expect(await dialog.findByText("tide-mango-4821")).toBeVisible();
  expect(dialog.getByText(/It's shown only once/)).toBeVisible();
  await userEvent.click(dialog.getByRole("button", { name: "Copy" }));
  await expect(navigator.clipboard.readText()).resolves.toBe("tide-mango-4821");
  await userEvent.click(dialog.getByRole("button", { name: "Done" }));
  expect(screen.queryByText("tide-mango-4821")).not.toBeInTheDocument();
});

test("a problem with a new user is shown at its field", async () => {
  vi.mocked(addUser).mockRejectedValue(
    new ApiError(422, "invalid", "Some of what you entered needs fixing.", {
      email: "That isn't an email address.",
    }),
  );
  renderAs("superuser", <UsersScreen />);
  await rowOf("Brian Otieno");
  await userEvent.click(screen.getByRole("button", { name: "Add user" }));
  const dialog = within(screen.getByRole("dialog"));
  await userEvent.type(dialog.getByLabelText("Full name"), "Lucy");
  await userEvent.type(dialog.getByLabelText("Email"), "lucy");
  await userEvent.click(dialog.getByRole("button", { name: "Add user" }));
  expect(await dialog.findByText("That isn't an email address.")).toBeVisible();
});

test("a role changes as soon as it's chosen", async () => {
  vi.mocked(changeUser).mockResolvedValue({ ...lucy, role: "admin" });
  renderAs("superuser", <UsersScreen />);
  const row = await rowOf("Lucy Chebet");
  await userEvent.selectOptions(row.getByRole("combobox"), "admin");
  expect(changeUser).toHaveBeenCalledWith(lucy.id, { role: "admin" });
  expect(await screen.findByRole("status")).toHaveTextContent("Lucy Chebet is now an admin.");
});

test("resetting a password asks first, then shows the new one", async () => {
  vi.mocked(resetPassword).mockResolvedValue({ user: lucy, temporary_password: "lake-ember-3307" });
  renderAs("superuser", <UsersScreen />);
  await userEvent.click(
    (await rowOf("Lucy Chebet")).getByRole("button", { name: "Reset password" }),
  );
  const dialog = within(screen.getByRole("dialog", { name: "Reset password for Lucy Chebet?" }));
  expect(resetPassword).not.toHaveBeenCalled();
  await userEvent.click(dialog.getByRole("button", { name: "Reset password" }));
  expect(resetPassword).toHaveBeenCalledWith(lucy.id);
  expect(await dialog.findByText("lake-ember-3307")).toBeVisible();
});

test("deactivating someone asks first", async () => {
  vi.mocked(changeUser).mockResolvedValue({ ...lucy, is_active: false });
  renderAs("superuser", <UsersScreen />);
  await userEvent.click((await rowOf("Lucy Chebet")).getByRole("button", { name: "Deactivate" }));
  expect(changeUser).not.toHaveBeenCalled();
  const dialog = within(screen.getByRole("dialog", { name: "Deactivate Lucy Chebet?" }));
  await userEvent.click(dialog.getByRole("button", { name: "Deactivate" }));
  expect(changeUser).toHaveBeenCalledWith(lucy.id, { is_active: false });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("someone deactivated can be let back in", async () => {
  vi.mocked(getUsers).mockResolvedValue([amina, { ...brian, is_active: false }]);
  vi.mocked(changeUser).mockResolvedValue(brian);
  renderAs("superuser", <UsersScreen />);
  const row = await rowOf("Brian Otieno");
  expect(row.getByText("Deactivated")).toBeVisible();
  await userEvent.click(row.getByRole("button", { name: "Reactivate" }));
  expect(changeUser).toHaveBeenCalledWith(brian.id, { is_active: true });
});

test("a name can be corrected", async () => {
  vi.mocked(changeUser).mockResolvedValue({ ...brian, name: "Brian O. Otieno" });
  renderAs("superuser", <UsersScreen />);
  await userEvent.click((await rowOf("Brian Otieno")).getByRole("button", { name: "Change name" }));
  const dialog = within(screen.getByRole("dialog", { name: "Change name" }));
  await userEvent.clear(dialog.getByLabelText("Full name"));
  await userEvent.type(dialog.getByLabelText("Full name"), "Brian O. Otieno");
  await userEvent.click(dialog.getByRole("button", { name: "Save name" }));
  expect(changeUser).toHaveBeenCalledWith(brian.id, { name: "Brian O. Otieno" });
});

test("it says whether people can sign themselves up", async () => {
  renderAs("superuser", <UsersScreen />);
  expect(await screen.findByText(/Self sign-up is on/)).toBeVisible();
});

test("when the list can't be read, it says so and offers another try", async () => {
  vi.mocked(getUsers).mockRejectedValueOnce(
    new ApiError(503, "unreachable", "Fumbo can't be reached."),
  );
  renderAs("superuser", <UsersScreen />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Fumbo can't be reached.");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await rowOf("Brian Otieno")).toBeTruthy();
});

test("it says how many tables each person sees", async () => {
  renderAs("superuser", <UsersScreen />);
  expect(await (await rowOf("Lucy Chebet")).findByText("1 of 2")).toBeVisible();
  expect((await rowOf("Brian Otieno")).getByText("All")).toBeVisible();
});
