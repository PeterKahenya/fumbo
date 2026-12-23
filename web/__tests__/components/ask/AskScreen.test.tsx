import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { AskScreen } from "@/components/ask/AskScreen";
import { getTables } from "@/lib/api/catalogue";
import { ApiError } from "@/lib/api/client";
import {
  askQuestion,
  getConversation,
  getConversations,
  getPartData,
  pinPart,
  startConversation,
} from "@/lib/api/conversations";
import { getDashboards } from "@/lib/api/dashboards";
import { NO_DRAFT, useAssistantStore } from "@/lib/stores/assistant-store";
import type { AnswerEvent } from "@/lib/types/conversations";
import {
  answerParts,
  makeAnswer,
  makeConversation,
  makeDashboard,
  makeQuestion,
  makeResult,
  makeTable,
  uuid,
} from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/conversations");
vi.mock("@/lib/api/catalogue");
vi.mock("@/lib/api/dashboards");
vi.mock("next/navigation", () => ({
  usePathname: () => "/interact",
  useRouter: () => ({ push }),
}));

const C = uuid(500);
const bills = makeTable({ id: uuid(210), title: "Treasury bill auctions" });
const box = () => screen.getByRole("textbox", { name: "Ask a question about the data" });

let say: (event: AnswerEvent) => void;
let finish: () => void;

beforeEach(() => {
  vi.clearAllMocks();
  useAssistantStore.setState({ draft: NO_DRAFT, live: null, problem: null });
  vi.mocked(getConversations).mockResolvedValue([makeConversation()]);
  vi.mocked(getConversation).mockResolvedValue(makeConversation());
  vi.mocked(startConversation).mockResolvedValue(makeConversation({ title: "", messages: [] }));
  vi.mocked(getPartData).mockResolvedValue(makeResult());
  vi.mocked(getTables).mockResolvedValue([makeTable(), bills]);
  vi.mocked(getDashboards).mockResolvedValue([]);
  vi.mocked(askQuestion).mockImplementation((_, __, onEvent, signal) => {
    say = onEvent;
    return new Promise((resolve, reject) => {
      finish = resolve;
      signal?.addEventListener("abort", () => reject(new Error("Stopped")));
    });
  });
});

test("a conversation shows its questions and answers", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
    "Shilling vs dollar this year",
  );
  expect(screen.getByText("How has the shilling moved this year?")).toBeVisible();
  expect(screen.getByText("steady")).toBeVisible();
  expect(screen.getByText("Looked in Exchange rates")).toBeVisible();
  expect(screen.getByText("Read 52 rows")).toBeVisible();
  expect(await screen.findByRole("heading", { name: "KES per US dollar, 2026" })).toBeVisible();
  const used = screen.getByText(/^Used:/);
  expect(within(used).getByRole("link", { name: "Exchange rates" })).toHaveAttribute(
    "href",
    `/visualize/${uuid(200)}`,
  );
  expect(screen.getByText(/^Read only/)).toBeVisible();
});

test("past conversations are listed, with this one marked", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  const past = within(await screen.findByRole("navigation", { name: "Conversations" }));
  expect(await past.findByRole("link", { name: "Shilling vs dollar this year" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(past.getByRole("link", { name: "New question" })).toHaveAttribute("href", "/interact");
});

test("a new question starts a conversation and goes to it", async () => {
  renderAs("explorer", <AskScreen />);
  await userEvent.type(box(), "How has the shilling moved?{Enter}");
  await waitFor(() => expect(push).toHaveBeenCalledWith(`/interact/${C}`));
  expect(vi.mocked(askQuestion).mock.calls[0]!.slice(0, 2)).toEqual([
    C,
    { text: "How has the shilling moved?", table_ids: [] },
  ]);
  expect(box()).toHaveValue("");
});

test("an answer appears as it's made, then in its finished parts", async () => {
  vi.mocked(getConversation).mockResolvedValue(makeConversation({ messages: [] }));
  renderAs("explorer", <AskScreen conversationId={C} />);
  await screen.findByRole("heading", { level: 1 });
  await userEvent.type(box(), "And the euro?{Enter}");
  expect(screen.getByText("And the euro?")).toBeVisible();
  act(() => say({ type: "trace", text: "Looked in Exchange rates" }));
  expect(screen.getByText("Looked in Exchange rates")).toBeVisible();
  act(() => say({ type: "token", text: "The euro is" }));
  expect(screen.getByText("The euro is")).toBeVisible();

  vi.mocked(getConversation).mockResolvedValue(
    makeConversation({ messages: [makeQuestion("And the euro?"), makeAnswer()] }),
  );
  act(() => {
    answerParts.forEach((part) => say({ type: "part", part }));
    say({ type: "end", message_id: uuid(502) });
    finish();
  });
  expect(await screen.findByText("steady")).toBeVisible();
  expect(screen.queryByText("The euro is")).not.toBeInTheDocument();
  await waitFor(() => expect(getConversation).toHaveBeenCalledTimes(2));
  expect(screen.getAllByText("steady")).toHaveLength(1);
  expect(screen.getAllByText("And the euro?")).toHaveLength(2); // the question, and a follow-up
});

test("what to ask next is one click away", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.click(await screen.findByRole("button", { name: "And the euro?" }));
  expect(vi.mocked(askQuestion).mock.calls[0]![1]).toEqual({
    text: "And the euro?",
    table_ids: [],
  });
});

test("an answer can be stopped, and its question asked again", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "And the pound?{Enter}");
  vi.mocked(getConversation).mockResolvedValue(
    makeConversation({ messages: [makeQuestion("And the pound?")] }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(await screen.findByText("This question has no answer.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(askQuestion).toHaveBeenCalledTimes(2);
});

test("Shift and Enter starts a new line, and an empty question isn't asked", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "  {Enter}");
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  await userEvent.clear(box());
  await userEvent.type(box(), "One{Shift>}{Enter}{/Shift}two");
  expect(box()).toHaveValue("One\ntwo");
  expect(askQuestion).not.toHaveBeenCalled();
});

test("a table is named with @", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "Compare @");
  expect(await screen.findAllByRole("option")).toHaveLength(2);
  await userEvent.type(box(), "bill");
  expect(screen.getByRole("option", { name: "Treasury bill auctions" })).toBeVisible();
  expect(screen.getAllByRole("option")).toHaveLength(1);
  await userEvent.keyboard("{Enter}");
  expect(box()).toHaveValue("Compare @Treasury bill auctions ");
  expect(screen.queryByRole("option")).not.toBeInTheDocument();
  await userEvent.type(box(), "now{Enter}");
  expect(vi.mocked(askQuestion).mock.calls[0]![1]).toEqual({
    text: "Compare @Treasury bill auctions now",
    table_ids: [bills.id],
  });
});

test("Escape puts the list of tables away", async () => {
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "Compare @");
  await screen.findAllByRole("option");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("option")).not.toBeInTheDocument();
});

test("a table can be named from its own page", async () => {
  renderAs("explorer", <AskScreen tableId={bills.id} />);
  await waitFor(() => expect(box()).toHaveValue("@Treasury bill auctions "));
});

test("a new question offers a start from the tables there are", async () => {
  renderAs("explorer", <AskScreen />);
  await userEvent.click(
    await screen.findByRole("button", { name: "What are the latest figures in Exchange rates?" }),
  );
  await waitFor(() =>
    expect(vi.mocked(askQuestion).mock.calls[0]![1]).toEqual({
      text: "What are the latest figures in Exchange rates?",
      table_ids: [uuid(200)],
    }),
  );
});

test("someone who sees no tables is told so", async () => {
  vi.mocked(getTables).mockResolvedValue([]);
  renderAs("explorer", <AskScreen />);
  expect(await screen.findByText("You can't see any data tables yet")).toBeVisible();
});

test("a chart is pinned to a chosen dashboard", async () => {
  vi.mocked(getDashboards).mockResolvedValue([
    makeDashboard({ id: uuid(310), title: "My dashboard", is_default: true }),
    makeDashboard({ id: uuid(311), title: "FX desk" }),
    makeDashboard({ id: uuid(312), title: "Macro weekly", scope: "shared", author: "Brian" }),
    makeDashboard({ id: uuid(313), title: "Exchange rates", table_id: uuid(200) }),
  ]);
  vi.mocked(pinPart).mockResolvedValue({ dashboard_id: uuid(311), widget_id: uuid(301) });
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.click(await screen.findByRole("button", { name: "Pin to dashboard" }));
  const dialog = within(screen.getByRole("dialog", { name: "Pin to a dashboard" }));
  expect(await dialog.findByRole("radio", { name: /My dashboard/ })).toBeChecked();
  expect(dialog.getAllByRole("radio")).toHaveLength(2); // explorers can't change shared ones
  await userEvent.click(dialog.getByRole("radio", { name: /FX desk/ }));
  await userEvent.click(dialog.getByRole("button", { name: "Pin" }));
  expect(pinPart).toHaveBeenCalledWith(uuid(502), 1, uuid(311));
  expect(await screen.findByText("Pinned to FX desk.")).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("admins can also pin to a shared dashboard, and My dashboard is made when needed", async () => {
  vi.mocked(getDashboards).mockResolvedValue([
    makeDashboard({ id: uuid(312), title: "Macro weekly", scope: "shared", author: "Brian" }),
  ]);
  vi.mocked(pinPart).mockResolvedValue({ dashboard_id: uuid(310), widget_id: uuid(301) });
  renderAs("admin", <AskScreen conversationId={C} />);
  await userEvent.click(await screen.findByRole("button", { name: "Pin to dashboard" }));
  expect(await screen.findByRole("radio", { name: /Macro weekly/ })).not.toBeChecked();
  expect(screen.getByRole("radio", { name: /My dashboard/ })).toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "Pin" }));
  expect(pinPart).toHaveBeenCalledWith(uuid(502), 1, null);
  expect(await screen.findByText("Pinned to My dashboard.")).toBeVisible();
});

test("an answer that uses a table hidden since then says so", async () => {
  vi.mocked(getConversation).mockResolvedValue(
    makeConversation({
      messages: [makeQuestion("Hm?"), makeAnswer({ parts: [], has_hidden_parts: true })],
    }),
  );
  renderAs("explorer", <AskScreen conversationId={C} />);
  expect(
    await screen.findByText(
      "Part of this answer isn't shown because it uses a table you can't see any more.",
    ),
  ).toBeVisible();
});

test("a refused question says why and stays to be sent again", async () => {
  vi.mocked(askQuestion).mockRejectedValue(
    new ApiError(429, "too_many_questions", "Too many questions. Try again in 4 minutes."),
  );
  renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "And the pound?{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 4 minutes.");
  expect(box()).toHaveValue("And the pound?");
});

test("a conversation that isn't there says so", async () => {
  vi.mocked(getConversation).mockRejectedValue(
    new ApiError(404, "not_found", "That conversation doesn't exist."),
  );
  renderAs("explorer", <AskScreen conversationId={C} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("That conversation doesn't exist.");
});

test("a new question's page doesn't show what is being answered elsewhere", async () => {
  const { unmount } = renderAs("explorer", <AskScreen conversationId={C} />);
  await userEvent.type(await screen.findByRole("textbox"), "And the pound?{Enter}");
  unmount();
  renderAs("explorer", <AskScreen />);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Ask about the data");
  expect(screen.queryByText("And the pound?")).not.toBeInTheDocument();
});
