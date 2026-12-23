"use client";

import { useEffect, useRef, useState } from "react";
import { NoTables } from "@/components/catalogue/CatalogueScreen";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { Loaded, Problem } from "@/components/ui/states";
import { useTables } from "@/lib/hooks/useCatalogue";
import { useAsk, useConversation } from "@/lib/hooks/useConversations";
import {
  isAnswering,
  useAssistantStore,
  type LiveAnswer,
  type Question,
} from "@/lib/stores/assistant-store";
import type { TableRef, TableSummary } from "@/lib/types/catalogue";
import type { Message } from "@/lib/types/conversations";
import { namedIn } from "@/lib/utils/mentions";
import { Conversations } from "./Conversations";
import {
  Answer,
  AnswerSoFar,
  followUpsOf,
  QuestionBubble,
  questionOf,
  Unanswered,
} from "./Messages";
import { PinDialog } from "./PinDialog";
import { QuestionBox } from "./QuestionBox";

const NEAR_END_PX = 240;
const STARTERS = 3;

type AskScreenProps = {
  /** Without one, the first question starts a conversation. */
  conversationId?: string;
  /** A table to ask about, named in the question to begin with. */
  tableId?: string;
};

/** Questions about the data in plain words, and Fumbo's answers. */
export function AskScreen({ conversationId, tableId }: AskScreenProps) {
  const id = conversationId ?? null;
  const { data: conversation, error, mutate } = useConversation(id);
  const { data: tables } = useTables();
  const live = useAssistantStore((store) => store.live);
  const problem = useAssistantStore((store) => store.problem);
  const send = useAsk(id);
  const [hasAsked, setHasAsked] = useState(false);
  const [pinning, setPinning] = useState<{ messageId: string; index: number } | null>(null);
  useTableInDraft(tableId, tables);

  // Without a conversation yet, only a question asked here is the one that starts it.
  const isHere = live && (id ? live.conversationId === id : hasAsked && isAnswering(live));
  const said = withLive(conversation?.messages ?? [], isHere ? live : null);
  const now = isHere && isAnswering(live) ? live : null;
  const title = conversation?.title || (isHere && live.question) || "Ask about the data";
  const end = useEndInView(said.length, now);

  const last = said.at(-1);
  const suggested: Question[] = id
    ? followUpsOf(last?.parts ?? []).map((text) => ({ text, tables: [] }))
    : now
      ? []
      : startersFrom(tables ?? []);
  function ask(question: Question): Promise<void> {
    setHasAsked(true);
    return send(question);
  }
  const pin = (messageId: string, index: number) => setPinning({ messageId, index });

  return (
    <Page
      crumbs={[
        { label: "Ask", href: id ? "/interact" : undefined },
        ...(id ? [{ label: title }] : []),
      ]}
      title={<span className="line-clamp-2 break-words">{title}</span>}
      subtitle="Answers use only the tables you can see. Fumbo reads data; it never changes it."
      aside={<Conversations current={id} />}
    >
      <div className="flex w-full max-w-[832px] flex-1 flex-col gap-section-gap">
        {id && !said.length && (
          <Loaded data={conversation} error={error} onRetry={mutate}>
            {() => null}
          </Loaded>
        )}
        {said.map((message) => (
          <Said key={message.id} message={message} onPin={pin} />
        ))}
        {last?.role === "user" && !now && (
          <Unanswered
            onAskAgain={() => {
              const text = questionOf(last);
              void ask({ text, tables: namedIn(text, tables ?? []) });
            }}
          />
        )}
        {now && <AnswerSoFar {...now} />}
        {!id && tables?.length === 0 ? (
          <NoTables />
        ) : (
          <div className="sticky bottom-0 mt-auto flex flex-col gap-md bg-surface pt-lg pb-sm">
            <Problem error={problem} />
            {suggested.length > 0 && (
              <div className="flex flex-wrap gap-sm">
                {suggested.map((question) => (
                  <Button
                    key={question.text}
                    size="small"
                    className="h-auto max-w-full py-xs !whitespace-normal text-on-surface-muted"
                    disabled={isAnswering(live)}
                    onClick={() => ask(question)}
                  >
                    {question.text}
                  </Button>
                ))}
              </div>
            )}
            <QuestionBox onAsk={ask} canStop={now !== null} />
            <p className="flex items-center gap-sm text-label-sm font-normal text-on-surface-subtle">
              <Icon name="lock" size={11} className="shrink-0" />
              Read only. Answers can&apos;t change stored data, and never include tables you
              don&apos;t have access to.
            </p>
          </div>
        )}
        <div ref={end} aria-hidden="true" />
      </div>
      {pinning && <PinDialog {...pinning} onClose={() => setPinning(null)} />}
    </Page>
  );
}

type SaidMessage = Omit<Message, "created_at">;

function Said({
  message,
  onPin,
}: {
  message: SaidMessage;
  onPin: (messageId: string, index: number) => void;
}) {
  const { id, role, parts, has_hidden_parts } = message;
  if (role === "user") return <QuestionBubble>{questionOf(message)}</QuestionBubble>;
  return <Answer id={id} parts={parts} hasHiddenParts={has_hidden_parts} onPin={onPin} />;
}

/** Put what was just asked and its answer after what was said before, and nothing twice. */
function withLive(messages: Message[], live: LiveAnswer | null): SaidMessage[] {
  if (!live || messages.some(({ id }) => id === live.answer?.id)) return messages;
  const said: SaidMessage[] = [...messages];
  const last = messages.at(-1);
  if (last?.role !== "user" || questionOf(last) !== live.question) {
    const words = { kind: "text", index: 0, tables: [], text: live.question };
    said.push({ id: "asked", role: "user", parts: [words], has_hidden_parts: false });
  }
  if (live.answer) said.push({ ...live.answer, role: "assistant", has_hidden_parts: false });
  return said;
}

/** Questions to begin with, about the tables that changed last. */
const startersFrom = (tables: readonly TableSummary[]): Question[] =>
  tables
    .toSorted((a, b) => Date.parse(b.last_changed_at) - Date.parse(a.last_changed_at))
    .slice(0, STARTERS)
    .map(({ id, title }) => ({
      text: `What are the latest figures in ${title}?`,
      tables: [{ id, title }],
    }));

/** Name a table in the question box once, when someone comes from that table's page. */
function useTableInDraft(tableId: string | undefined, tables: TableRef[] | undefined): void {
  const setDraft = useAssistantStore((store) => store.setDraft);
  const table = tables?.find(({ id }) => id === tableId);
  const [id, title] = [table?.id, table?.title];
  const [before] = useState(() => useAssistantStore.getState().draft);
  useEffect(() => {
    if (!id || !title) return;
    if (useAssistantStore.getState().draft !== before) return; // they've begun to type
    setDraft({ text: `@${title} `, tables: [{ id, title }] });
  }, [id, title, before, setDraft]);
}

/** Keep the end of a conversation in view as it grows, unless someone has scrolled away. */
function useEndInView(count: number, now: LiveAnswer | null) {
  const end = useRef<HTMLDivElement>(null);
  const question = now?.question;
  useEffect(() => {
    if (count || question) end.current?.scrollIntoView?.({ block: "end" });
  }, [count, question]);
  useEffect(() => {
    const { scrollHeight } = document.documentElement;
    const isNear = scrollHeight - window.innerHeight - window.scrollY < NEAR_END_PX;
    if (now && isNear) end.current?.scrollIntoView?.({ block: "end" });
  }, [now]);
  return end;
}
