"use client";

import { useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { Icon } from "@/components/ui/Icon";
import { useTables } from "@/lib/hooks/useCatalogue";
import { isAnswering, useAssistantStore, type Question } from "@/lib/stores/assistant-store";
import type { TableRef } from "@/lib/types/catalogue";
import { mentionAt, namedIn, withMention } from "@/lib/utils/mentions";

const MAX_QUESTION_CHARS = 4_000;
const MAX_NAMED_TABLES = 10;
const MAX_SUGGESTED = 6;

const ROUND_BUTTON =
  "grid size-[34px] shrink-0 place-items-center rounded-sm transition-colors disabled:opacity-40";

type QuestionBoxProps = {
  onAsk: (question: Question) => void;
  /** Whether what is being answered now was asked here. */
  canStop: boolean;
};

/** Where questions are typed. Typing @ names a data table. */
export function QuestionBox({ onAsk, canStop }: QuestionBoxProps) {
  const { draft, setDraft, stop } = useAssistantStore();
  const isBusy = useAssistantStore(({ live }) => isAnswering(live));
  const { data: tables = [] } = useTables();
  const [caret, setCaret] = useState(0);
  const [active, setActive] = useState(0);
  /** The place of an @ whose list was put away. */
  const [dismissed, setDismissed] = useState<number | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const nextCaret = useRef<number | null>(null);
  const listId = useId();

  const mention = mentionAt(draft.text, caret);
  const words = mention?.words.toLowerCase() ?? "";
  const suggested =
    mention && mention.start !== dismissed
      ? tables.filter(({ title }) => title.toLowerCase().includes(words)).slice(0, MAX_SUGGESTED)
      : [];
  const text = draft.text.trim();

  useLayoutEffect(() => {
    if (nextCaret.current === null) return;
    input.current?.setSelectionRange(nextCaret.current, nextCaret.current);
    nextCaret.current = null;
  }, [draft.text]);

  function choose({ id, title }: TableRef): void {
    if (!mention) return;
    const next = withMention(draft.text, caret, mention, { id, title });
    nextCaret.current = next.caret;
    setCaret(next.caret);
    setDraft({
      text: next.text,
      tables: [...draft.tables.filter((one) => one.id !== id), { id, title }],
    });
    input.current?.focus();
  }

  function send(): void {
    if (!text || isBusy) return;
    onAsk({ text, tables: namedIn(text, draft.tables).slice(0, MAX_NAMED_TABLES) });
  }

  function onKeyDown(event: KeyboardEvent): void {
    if (event.nativeEvent.isComposing) return; // Enter ends a word in some languages
    const chosen = suggested[active];
    if (chosen && mention) {
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      if (step) setActive((active + step + suggested.length) % suggested.length);
      else if (event.key === "Enter" || event.key === "Tab") choose(chosen);
      else if (event.key === "Escape") setDismissed(mention.start);
      else return;
      event.preventDefault();
      return;
    }
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    send();
  }

  return (
    <div className="relative">
      {suggested.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Data tables"
          className="absolute bottom-full left-0 z-30 mb-xs w-[320px] max-w-full animate-surface-enter overflow-hidden rounded-md border border-line bg-surface-panel py-xs text-body-sm shadow-popover"
        >
          {suggested.map((table, index) => (
            <li
              key={table.id}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              onMouseEnter={() => setActive(index)}
              onMouseDown={(event) => {
                event.preventDefault(); // the box keeps the keyboard
                choose(table);
              }}
              className={`flex cursor-pointer items-center gap-md px-lg py-sm ${index === active ? "bg-surface-control-hover" : ""}`}
            >
              <Icon name="tables" className="shrink-0 text-on-surface-muted" />
              <span className="truncate">{table.title}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-end gap-[10px] rounded-md border border-control-border bg-surface-inset py-[10px] pr-[10px] pl-[14px] focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent">
        <textarea
          ref={input}
          rows={2}
          aria-label="Ask a question about the data"
          aria-autocomplete="list"
          aria-controls={suggested.length ? listId : undefined}
          aria-activedescendant={suggested.length ? `${listId}-${active}` : undefined}
          placeholder="Ask about the data in plain words. Type @ to name a table."
          maxLength={MAX_QUESTION_CHARS}
          value={draft.text}
          onChange={(event) => {
            setDraft({ ...draft, text: event.target.value });
            setCaret(event.target.selectionStart);
            setActive(0);
          }}
          onSelect={(event) => setCaret(event.currentTarget.selectionStart)}
          onKeyDown={onKeyDown}
          className="field-sizing-content max-h-[200px] min-h-[46px] min-w-0 flex-1 resize-none bg-transparent py-xxs text-body-md outline-none placeholder:text-on-surface-subtle"
        />
        {canStop ? (
          <button
            type="button"
            aria-label="Stop"
            title="Stop"
            onClick={stop}
            className={`${ROUND_BUTTON} border border-line bg-surface-card hover:bg-surface-control-hover`}
          >
            <Icon name="stop" size={12} />
          </button>
        ) : (
          <button
            type="button"
            aria-label="Send"
            title={isBusy ? "Fumbo is still answering another question" : "Send"}
            disabled={!text || isBusy}
            onClick={send}
            className={`${ROUND_BUTTON} bg-primary text-on-primary hover:bg-primary-hover`}
          >
            <Icon name="arrow-up" size={15} />
          </button>
        )}
      </div>
    </div>
  );
}
