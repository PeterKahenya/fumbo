/** Naming a data table in a question with @. */

import type { TableRef } from "@/lib/types/catalogue";

/** Where a table is being named: the place of the @, and what follows it so far. */
export type Mention = { start: number; words: string };

const MENTION_RE = /(?:^|\s)@([^@\n]{0,60})$/;

/** Find the table being named where the cursor is, if one is. */
export function mentionAt(text: string, caret: number): Mention | null {
  const words = MENTION_RE.exec(text.slice(0, caret))?.[1];
  return words === undefined ? null : { start: caret - words.length - 1, words };
}

/** Put a table's name in place of what was typed of it, with the cursor after it. */
export function withMention(
  text: string,
  caret: number,
  { start }: Mention,
  { title }: TableRef,
): { text: string; caret: number } {
  const before = `${text.slice(0, start)}@${title}`;
  const after = text.slice(caret);
  return {
    text: before + (after.startsWith(" ") ? after : ` ${after}`),
    caret: before.length + 1,
  };
}

/** Return the tables that a question names. */
export const namedIn = (text: string, tables: readonly TableRef[]): TableRef[] =>
  tables.filter(({ title }) => text.includes(`@${title}`));
