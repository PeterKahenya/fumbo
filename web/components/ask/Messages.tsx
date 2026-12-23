"use client";

import Link from "next/link";
import { Fragment, type ReactNode } from "react";
import { GeneratedPart, Notice } from "@/components/generated/registry";
import { WorkingDots } from "@/components/runs/RunStatus";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { Logo } from "@/components/ui/Logo";
import { Markdown } from "@/components/ui/Markdown";
import type { LiveAnswer } from "@/lib/stores/assistant-store";
import type { TableRef } from "@/lib/types/catalogue";
import {
  followUpsPart,
  noticePart,
  textPart,
  tracePart,
  type Message,
} from "@/lib/types/conversations";

/** The words of a question. */
export const questionOf = ({ parts }: Pick<Message, "parts">): string =>
  parts.flatMap((part) => textPart.safeParse(part).data?.text ?? []).join("\n");

/** What to ask next, after an answer. */
export const followUpsOf = (parts: readonly unknown[]): string[] =>
  parts.flatMap((part) => followUpsPart.safeParse(part).data?.questions ?? []);

/** What someone asked. */
export function QuestionBubble({ children }: { children: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[70%] rounded-md border border-line bg-surface-card px-[13px] py-[9px] text-body-md break-words whitespace-pre-wrap max-sm:max-w-[90%]">
        {children}
      </p>
    </div>
  );
}

function FromFumbo({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-lg">
      <span className="grid size-[26px] shrink-0 place-items-center rounded-md border border-line">
        <Logo markOnly className="h-[13px]" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-lg pt-xxs">{children}</div>
    </div>
  );
}

function Trace({ lines }: { lines: readonly string[] }) {
  if (!lines.length) return null;
  return (
    <ul aria-label="What Fumbo looked at" className="text-body-sm text-on-surface-subtle">
      {lines.map((line, index) => (
        <li key={index} className="flex gap-md">
          <span aria-hidden="true">›</span>
          <span className="min-w-0 break-words">{line}</span>
        </li>
      ))}
    </ul>
  );
}

type AnswerProps = {
  id: string;
  parts: readonly unknown[];
  hasHiddenParts?: boolean;
  onPin: (messageId: string, index: number) => void;
};

/** An answer: what was looked at, then its parts, then the tables they draw on. */
export function Answer({ id, parts, hasHiddenParts, onPin }: AnswerProps) {
  const lines = parts.flatMap((part) => tracePart.safeParse(part).data?.lines ?? []);
  const shown = parts.filter(
    (part) => !tracePart.safeParse(part).success && !followUpsPart.safeParse(part).success,
  );
  return (
    <FromFumbo>
      <Trace lines={lines} />
      {shown.map((part, index) => (
        <GeneratedPart key={index} part={part} messageId={id} onPin={(place) => onPin(id, place)} />
      ))}
      {hasHiddenParts && (
        <Notice>
          Part of this answer isn&apos;t shown because it uses a table you can&apos;t see any more.
        </Notice>
      )}
      <Used tables={tablesOf(shown)} />
    </FromFumbo>
  );
}

/** The tables that the parts of an answer draw on. A notice says nothing about them. */
function tablesOf(parts: readonly unknown[]): TableRef[] {
  const used = new Map<string, TableRef>();
  for (const part of parts) {
    if (noticePart.safeParse(part).success) continue;
    const { tables } = part as { tables?: TableRef[] };
    tables?.forEach((table) => used.set(table.id, table));
  }
  return [...used.values()];
}

function Used({ tables }: { tables: TableRef[] }) {
  if (!tables.length) return null;
  return (
    <p className="flex items-center gap-sm text-caption text-on-surface-subtle">
      <Icon name="tables" size={12} className="shrink-0" />
      <span>
        {"Used: "}
        {tables.map(({ id, title }, index) => (
          <Fragment key={id}>
            {index > 0 && ", "}
            <Link href={`/visualize/${id}`} className="text-on-surface-muted hover:underline">
              {title}
            </Link>
          </Fragment>
        ))}
      </span>
    </p>
  );
}

/** An answer that is being made. */
export function AnswerSoFar({ trace, words }: Pick<LiveAnswer, "trace" | "words">) {
  return (
    <div aria-live="polite" aria-busy="true">
      <FromFumbo>
        <Trace lines={trace} />
        {words ? (
          <Markdown className="text-body-md">{words}</Markdown>
        ) : (
          <p className="flex items-center gap-md text-body-sm">
            {trace.length ? "Working it out" : "Looking for the right tables"}
            <WorkingDots />
          </p>
        )}
      </FromFumbo>
    </div>
  );
}

/** In place of an answer that was stopped or never came. */
export function Unanswered({ onAskAgain }: { onAskAgain: () => void }) {
  return (
    <FromFumbo>
      <div className="flex flex-wrap items-center gap-lg text-body-sm text-on-surface-subtle">
        <span>This question has no answer.</span>
        <Button size="small" icon="re-run" onClick={onAskAgain}>
          Ask again
        </Button>
      </div>
    </FromFumbo>
  );
}
