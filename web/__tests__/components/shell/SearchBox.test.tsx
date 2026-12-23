import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { SearchBox } from "@/components/shell/SearchBox";
import { ApiError } from "@/lib/api/client";
import { search } from "@/lib/api/home";
import { makeFound, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/home");

const box = () => screen.getByRole("combobox", { name: "Search" });

/** Where a link would lead, without going there. */
function followed(): string[] {
  const paths: string[] = [];
  document.addEventListener("click", (event) => {
    const link = (event.target as Element).closest("a");
    if (link) paths.push(link.getAttribute("href")!);
    event.preventDefault();
  });
  return paths;
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(search).mockResolvedValue(makeFound());
});

test("what is found is shown by kind", async () => {
  renderAs("admin", <SearchBox />);
  await userEvent.type(box(), "exchange");
  const tables = await screen.findByRole("group", { name: "Data tables" });
  expect(within(tables).getByRole("option", { name: /Exchange rates/ })).toHaveAttribute(
    "href",
    `/visualize/${uuid(200)}`,
  );
  const dashboards = screen.getByRole("group", { name: "Dashboards" });
  expect(within(dashboards).getByRole("option", { name: /Exchange desk/ })).toHaveAttribute(
    "href",
    `/dashboards/${uuid(300)}`,
  );
  const tasks = screen.getByRole("group", { name: "Tasks" });
  expect(within(tasks).getByRole("option", { name: /CBK weekly bulletin/ })).toHaveAttribute(
    "href",
    `/tasks/${uuid(50)}`,
  );
  const runs = screen.getByRole("group", { name: "Runs" });
  expect(within(runs).getByRole("option", { name: /CBK weekly bulletin #148/ })).toHaveAttribute(
    "href",
    `/runs/${uuid(148)}`,
  );
  expect(search).toHaveBeenCalledTimes(1); // once the typing pauses
  expect(search).toHaveBeenCalledWith("exchange");
});

test("explorers find tables and dashboards only", async () => {
  const { tables, dashboards } = makeFound();
  vi.mocked(search).mockResolvedValue({ tables, dashboards });
  renderAs("explorer", <SearchBox />);
  expect(box()).toHaveAttribute("placeholder", "Search tables, dashboards");
  await userEvent.type(box(), "exchange");
  await screen.findByRole("group", { name: "Data tables" });
  expect(screen.queryByRole("group", { name: "Runs" })).not.toBeInTheDocument();
});

test("it opens with a shortcut and works from the keyboard", async () => {
  const paths = followed();
  renderAs("admin", <SearchBox />);
  await userEvent.keyboard("{Meta>}k{/Meta}");
  expect(box()).toHaveFocus();
  await userEvent.keyboard("exchange");
  await screen.findByRole("group", { name: "Data tables" });
  await userEvent.keyboard("{ArrowDown}");
  expect(screen.getByRole("option", { name: /Exchange desk/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(box()).toHaveAttribute(
    "aria-activedescendant",
    screen.getByRole("option", { name: /Exchange desk/ }).id,
  );
  await userEvent.keyboard("{Enter}");
  expect(paths).toEqual([`/dashboards/${uuid(300)}`]);
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  expect(box()).toHaveValue("");
});

test("Control works where there is no command key, and Escape closes", async () => {
  renderAs("admin", <SearchBox />);
  await userEvent.keyboard("{Control>}k{/Control}");
  await userEvent.keyboard("exchange");
  await screen.findByRole("listbox");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
});

test("someone's own view of a table isn't found besides the table", async () => {
  const [view] = makeFound().dashboards;
  vi.mocked(search).mockResolvedValue(
    makeFound({ dashboards: [{ ...view!, table_id: uuid(200) }] }),
  );
  renderAs("admin", <SearchBox />);
  await userEvent.type(box(), "exchange");
  await screen.findByRole("group", { name: "Data tables" });
  expect(screen.queryByRole("group", { name: "Dashboards" })).not.toBeInTheDocument();
});

test("finding nothing says so", async () => {
  vi.mocked(search).mockResolvedValue({ tables: [], dashboards: [], tasks: [], runs: [] });
  renderAs("admin", <SearchBox />);
  await userEvent.type(box(), "zebra");
  expect(await screen.findByText("Nothing matches “zebra”.")).toBeVisible();
});

test("a search that fails says why", async () => {
  vi.mocked(search).mockRejectedValue(new ApiError(0, "unreachable", "Fumbo can't be reached."));
  renderAs("admin", <SearchBox />);
  await userEvent.type(box(), "rates");
  expect(await screen.findByRole("alert")).toHaveTextContent("Fumbo can't be reached.");
});

test("spaces alone search for nothing", async () => {
  renderAs("admin", <SearchBox />);
  await userEvent.type(box(), "   ");
  await waitFor(() => expect(box()).toHaveValue("   "));
  expect(search).not.toHaveBeenCalled();
});
