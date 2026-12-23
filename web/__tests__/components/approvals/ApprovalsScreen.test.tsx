import { screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { ApprovalsScreen } from "@/components/approvals/ApprovalsScreen";
import { getApprovals } from "@/lib/api/approvals";
import { getSettings } from "@/lib/api/settings";
import { makeApproval, makeChange, makeSettings, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/approvals");
vi.mock("@/lib/api/settings");
vi.mock("next/navigation", () => ({ usePathname: () => "/approvals", useRouter: () => ({}) }));

const decided = makeApproval({
  id: uuid(92),
  status: "decided",
  seconds_left: null,
  changes: [
    makeChange({
      kind: "delete_rows",
      status: "rejected",
      count: 24,
      is_revision: false,
      feedback: "Only the October duplicates.",
      decided_by: "Brian Otieno",
      decided_at: "2026-12-17T07:20:00Z",
    }),
  ],
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
  vi.mocked(getApprovals).mockResolvedValue({ approvals: [makeApproval(), decided], next: null });
});

test("what waits comes first, with what it would do and how long is left", async () => {
  renderAs("admin", <ApprovalsScreen />);
  const card = within(await screen.findByRole("region", { name: "CBK weekly bulletin #148" }));
  expect(card.getByText("Correct 4 rows in Exchange rates")).toBeVisible();
  expect(card.getByText("Revised figures")).toBeVisible();
  expect(card.getByText(/47:1\d/)).toBeVisible();
  expect(card.getByRole("link", { name: "Review" })).toHaveAttribute(
    "href",
    `/approvals/${uuid(90)}`,
  );
});

test("what was decided says how, by whom and what they said", async () => {
  renderAs("admin", <ApprovalsScreen />);
  const row = within(
    (await screen.findByRole("rowheader", { name: /Delete 24 rows from Exchange rates/ })).closest(
      "tr",
    )!,
  );
  expect(row.getByText("Rejected")).toBeVisible();
  expect(row.getByText("Brian Otieno")).toBeVisible();
  expect(row.getByText("“Only the October duplicates.”")).toBeVisible();
});

test("with nothing waiting, it says so", async () => {
  vi.mocked(getApprovals).mockResolvedValue({ approvals: [], next: null });
  renderAs("admin", <ApprovalsScreen />);
  expect(await screen.findByText("Nothing is waiting for a decision")).toBeVisible();
});
