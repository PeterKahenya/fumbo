import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { NewTaskScreen } from "@/components/tasks/NewTaskScreen";
import { ApiError } from "@/lib/api/client";
import { uploadFile } from "@/lib/api/files";
import { getSettings } from "@/lib/api/settings";
import { createTask } from "@/lib/api/tasks";
import { makeFile, makeSettings, makeTask, uuid } from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/tasks");
vi.mock("@/lib/api/files");
vi.mock("@/lib/api/settings");
vi.mock("next/navigation", () => ({
  usePathname: () => "/tasks/new",
  useRouter: () => ({ push }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
  vi.mocked(createTask).mockResolvedValue(makeTask());
});

const inWords = () => screen.getByRole("complementary", { name: "In plain words" });
const create = () => userEvent.click(screen.getByRole("button", { name: "Create task" }));

test("a page read every Monday and Friday", async () => {
  renderAs("admin", <NewTaskScreen />);
  await userEvent.type(screen.getByLabelText("Name"), "CBK weekly bulletin");
  await userEvent.type(screen.getByLabelText("Web address"), "https://www.centralbank.go.ke/rates");
  await userEvent.click(screen.getByRole("checkbox", { name: "Monday" }));
  fireEvent.change(screen.getByLabelText("At"), { target: { value: "09:15" } });
  expect(inWords()).toHaveTextContent(
    "Every Monday and Friday at 09:15, Fumbo will read www.centralbank.go.ke/rates",
  );
  await create();
  expect(createTask).toHaveBeenCalledWith({
    name: "CBK weekly bulletin",
    description: "",
    source: "web_page",
    source_url: "https://www.centralbank.go.ke/rates",
    trigger: "recurring",
    cron: "15 9 * * 1,5",
    timezone: "Africa/Nairobi",
    special_instructions: "",
  });
  expect(push).toHaveBeenCalledWith(`/tasks/${uuid(50)}`);
});

test("files that arrive start their own task", async () => {
  renderAs("admin", <NewTaskScreen pattern="inbox/kra_*.pdf" />);
  expect(screen.getByRole("radio", { name: /Files that arrive/ })).toBeChecked();
  expect(screen.getByLabelText("Which files")).toHaveValue("inbox/kra_*.pdf");
  expect(screen.getByRole("radio", { name: /When a file arrives/ })).toBeChecked();
  expect(screen.queryByRole("radio", { name: /On a schedule/ })).not.toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Name"), "KRA revenue");
  await create();
  expect(createTask).toHaveBeenCalledWith(
    expect.objectContaining({
      source: "watched",
      watch_pattern: "inbox/kra_*.pdf",
      trigger: "file_arrival",
    }),
  );
  expect(vi.mocked(createTask).mock.calls[0]![0]).not.toHaveProperty("cron");
});

test("a file shows how much is uploaded, then its name", async () => {
  let finish = () => {};
  vi.mocked(uploadFile).mockImplementation((_, onProgress) => {
    onProgress(0.4);
    return new Promise((resolve) => {
      finish = () => resolve(makeFile({ name: "auctions.xlsx" }));
    });
  });
  renderAs("admin", <NewTaskScreen />);
  await userEvent.type(screen.getByLabelText("Name"), "Auctions");
  await userEvent.click(screen.getByRole("radio", { name: /A file/ }));
  await userEvent.upload(
    screen.getByLabelText(/Drop a file here/),
    new File(["a"], "auctions.xlsx"),
  );
  expect(screen.getByRole("progressbar", { name: "Uploading auctions.xlsx" })).toHaveAttribute(
    "aria-valuenow",
    "40",
  );
  expect(screen.getByRole("button", { name: "Create task" })).toBeDisabled();
  finish();
  expect(await screen.findByText("auctions.xlsx")).toBeVisible();
  await create();
  expect(createTask).toHaveBeenCalledWith(
    expect.objectContaining({ source: "file", upload_id: uuid(70), trigger: "one_off" }),
  );
});

test("a file that is refused says why", async () => {
  vi.mocked(uploadFile).mockRejectedValue(
    new ApiError(413, "file_too_big", "Files can be up to 200 MB."),
  );
  renderAs("admin", <NewTaskScreen />);
  await userEvent.click(screen.getByRole("radio", { name: /A file/ }));
  await userEvent.upload(screen.getByLabelText(/Drop a file here/), new File(["a"], "a.zip"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Files can be up to 200 MB.");
});

test("what's missing is said at each field, and nothing is sent", async () => {
  renderAs("admin", <NewTaskScreen />);
  await create();
  expect(screen.getByLabelText("Name")).toBeInvalid();
  expect(screen.getByLabelText("Name")).toHaveAccessibleDescription(/Give the task a name\./);
  expect(screen.getByLabelText("Web address")).toHaveAccessibleDescription(
    /Give the page's web address\./,
  );
  expect(createTask).not.toHaveBeenCalled();
});

test("what the service finds wrong is said at its field", async () => {
  vi.mocked(createTask).mockRejectedValue(
    new ApiError(422, "invalid", "Some fields need fixing.", {
      source_url: "Give a full web address, starting with http:// or https://.",
    }),
  );
  renderAs("admin", <NewTaskScreen />);
  await userEvent.type(screen.getByLabelText("Name"), "Bulletin");
  await userEvent.type(screen.getByLabelText("Web address"), "centralbank");
  await create();
  await waitFor(() =>
    expect(screen.getByLabelText("Web address")).toHaveAccessibleDescription(/full web address/),
  );
  expect(push).not.toHaveBeenCalled();
});

test("a suggestion adds its sentence to the instructions", async () => {
  renderAs("admin", <NewTaskScreen />);
  const notes = screen.getByLabelText("Instructions for Fumbo");
  await userEvent.type(notes, "Ignore page 1.");
  await userEvent.click(screen.getByRole("button", { name: "Skip the commentary pages" }));
  expect(notes).toHaveValue("Ignore page 1. Skip the commentary pages.");
});

test("a monthly schedule asks for the day of the month", async () => {
  renderAs("admin", <NewTaskScreen />);
  await userEvent.click(screen.getByRole("radio", { name: "Monthly" }));
  await userEvent.selectOptions(screen.getByLabelText("Day of the month"), "22");
  expect(within(inWords()).getByText(/On the 22nd of every month at 15:30/)).toBeVisible();
});
