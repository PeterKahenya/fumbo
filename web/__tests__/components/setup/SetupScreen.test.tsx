import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { SetupScreen } from "@/components/setup/SetupScreen";
import { ApiError } from "@/lib/api/client";
import { changeSettings, completeSetup } from "@/lib/api/settings";
import { createTask } from "@/lib/api/tasks";
import { goTo } from "@/lib/utils/navigate";
import { makeSettings, makeTask } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/settings");
vi.mock("@/lib/api/tasks");
vi.mock("@/lib/utils/navigate");

const before = makeSettings({ is_setup_complete: false, setup_completed_at: null });
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(changeSettings).mockResolvedValue(before);
  vi.mocked(completeSetup).mockResolvedValue(makeSettings());
  vi.mocked(createTask).mockResolvedValue(makeTask());
});

const click = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));

async function addPage(name: string): Promise<void> {
  await click(/A web page/);
  await userEvent.type(screen.getByLabelText("Name"), name);
  await userEvent.type(screen.getByLabelText("Web address"), "https://example.com/rates");
  await click("Add task");
}

test("the theme can be changed during setup", () => {
  renderAs("superuser", <SetupScreen settings={before} />);
  expect(screen.getByRole("button", { name: "Use light theme" })).toBeVisible();
});

test("nothing is saved until the last step", async () => {
  renderAs("superuser", <SetupScreen settings={before} />);
  await userEvent.click(screen.getByRole("radio", { name: "4 hours" }));
  await click("Next");
  await userEvent.click(screen.getByRole("switch", { name: "A run fails" }));
  await click("Next");
  await addPage("Rates");
  expect(
    within(screen.getByRole("list", { name: "Tasks to create" })).getByText("Rates"),
  ).toBeVisible();
  expect(changeSettings).not.toHaveBeenCalled();
  expect(createTask).not.toHaveBeenCalled();
  await click("Finish setup");
  expect(changeSettings).toHaveBeenCalledWith(
    expect.objectContaining({
      approval_timeout_minutes: 240,
      email_on_run_failed: !before.email_on_run_failed,
    }),
  );
  expect(createTask).toHaveBeenCalledWith(expect.objectContaining({ name: "Rates" }));
  expect(completeSetup).toHaveBeenCalled();
  expect(await screen.findByText("Fumbo is set up")).toBeVisible();
  await click("Go to Fumbo");
  expect(goTo).toHaveBeenCalledWith("/");
});

test("the first tasks can be skipped", async () => {
  renderAs("superuser", <SetupScreen settings={before} />);
  await click("Next");
  await click("Next");
  await click("Skip and finish");
  expect(completeSetup).toHaveBeenCalled();
  expect(createTask).not.toHaveBeenCalled();
});

test("when a task is refused, trying again doesn't create the others twice", async () => {
  vi.mocked(createTask)
    .mockResolvedValueOnce(makeTask())
    .mockRejectedValueOnce(new ApiError(422, "invalid", "That page can't be used."));
  renderAs("superuser", <SetupScreen settings={before} />);
  await click("Next");
  await click("Next");
  await addPage("First");
  await addPage("Second");
  await click("Finish setup");
  expect(await screen.findByRole("alert")).toHaveTextContent("That page can't be used.");
  expect(completeSetup).not.toHaveBeenCalled();
  await click("Finish setup");
  expect(vi.mocked(createTask).mock.calls.map(([task]) => task.name)).toEqual([
    "First",
    "Second",
    "Second",
  ]);
  expect(await screen.findByText("Fumbo is set up")).toBeVisible();
});
