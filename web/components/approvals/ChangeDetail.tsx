"use client";

import type { ReactNode } from "react";
import { Icon } from "@/components/ui/Icon";
import { Markdown } from "@/components/ui/Markdown";
import { useSettings } from "@/lib/hooks/useSettings";
import type { Operation, Preview, PreviewColumn, PreviewRow } from "@/lib/types/approvals";
import { consequences, operationTitle, typeOf } from "@/lib/utils/approval-words";
import { countOf, formatNumber } from "@/lib/utils/format";
import { pagesInWords } from "@/lib/utils/run-log";
import { describeType, formatDifference, formatValue } from "@/lib/utils/values";
import { KindLabel } from "./Outcome";

/** Everything someone needs to decide about one change. */
export function ChangeDetail({ operation }: { operation: Operation }) {
  const { kind, preview } = operation;
  const { approved, rejected } = consequences(operation);
  return (
    <div className="flex min-w-0 flex-col gap-xl">
      <div>
        <p className="flex flex-wrap items-center gap-md text-caption text-on-surface-subtle">
          <KindLabel change={{ kind, is_revision: preview.is_revision ?? false }} />
          {scopeWords(operation)}
        </p>
        <h2 className="mt-md text-[20px] leading-tight font-semibold tracking-tight">
          {operationTitle(operation)}
        </h2>
      </div>
      <div className="flex gap-lg rounded-md border border-line bg-surface-inset p-[14px]">
        <Icon name="ask" size={15} className="mt-xxs text-on-surface-subtle" />
        <div className="min-w-0">
          <h3 className="figure text-eyebrow text-on-surface-subtle uppercase">Why Fumbo asks</h3>
          <p className="mt-xs break-words">{preview.reason}</p>
        </div>
      </div>
      <Change operation={operation} />
      <SourceExcerpt operation={operation} />
      <div className="grid grid-cols-1 gap-lg md:grid-cols-2">
        <Consequence mark="bg-good" title="If you approve">
          {approved}
        </Consequence>
        <Consequence mark="border-[1.5px] border-on-surface-muted" title="If you reject">
          {rejected}
        </Consequence>
      </div>
    </div>
  );
}

function scopeWords({ kind, preview }: Operation): string {
  if (kind === "create_table")
    return `New table · ${countOf(preview.columns?.length ?? 0, "column")}`;
  const size = preview.count ?? preview.row_count;
  return size === null
    ? preview.table_title
    : `${preview.table_title} · ${countOf(size, "stored row")}`;
}

function Consequence({ mark, title, children }: { mark: string; title: string; children: string }) {
  return (
    <div className="rounded-md border border-line px-[14px] py-lg">
      <h3 className="mb-xs flex items-center gap-md font-medium">
        <span aria-hidden="true" className={`size-[7px] rounded-sm ${mark}`} />
        {title}
      </h3>
      <p className="text-body-sm text-on-surface-muted">{children}</p>
    </div>
  );
}

function Change({ operation: { kind, preview } }: { operation: Operation }) {
  switch (kind) {
    case "create_table":
      return <NewTable preview={preview} />;
    case "change_column":
      return <ChangedColumn preview={preview} />;
    case "update_rows":
      return <ChangedRows preview={preview} />;
    case "delete_rows":
      return <DeletedRows preview={preview} />;
    default:
      return <Removed preview={preview} />;
  }
}

function NewTable({ preview }: { preview: Preview }) {
  const { data: settings } = useSettings();
  const isHidden = settings?.new_table_visibility === "granted";
  return (
    <>
      <div className="overflow-hidden rounded-md border border-line">
        <div className="p-[14px]">
          <h3 className="text-headline-md">{preview.table_title}</h3>
          <p className="text-body-sm text-on-surface-muted">{preview.description}</p>
        </div>
        <div className="overflow-x-auto">
          <table className="data-table min-w-[560px]">
            <thead>
              <tr>
                <th scope="col">Column</th>
                <th scope="col">Holds</th>
                <th scope="col">Meaning</th>
              </tr>
            </thead>
            <tbody>
              {preview.columns?.map((column) => (
                <tr key={column.title}>
                  <th scope="row" className="font-medium">
                    {column.title}
                  </th>
                  <td className="text-on-surface-muted">{describeType(typeOf(column))}</td>
                  <td className="whitespace-normal text-on-surface-subtle">
                    {column.description}
                    {column.refers_to && ` Refers to ${column.refers_to}.`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {settings && (
        <p className="flex gap-md text-body-sm text-on-surface-muted">
          <Icon name={isHidden ? "hidden" : "visible"} className="mt-xxs" />
          {isHidden
            ? "Hidden from explorers until you grant access. That's your setting for new tables. Admins see it straight away."
            : "Everyone sees it straight away. That's your setting for new tables."}
        </p>
      )}
    </>
  );
}

function ColumnBox({ when, column }: { when: string; column: PreviewColumn }) {
  return (
    <div className="min-w-0 rounded-md border border-line p-[14px]">
      <p className="figure text-eyebrow text-on-surface-subtle uppercase">{when}</p>
      <p className="mt-xs font-semibold">{column.title}</p>
      <p className="text-body-sm text-on-surface-muted">{describeType(typeOf(column))}</p>
      <p className="text-body-sm text-on-surface-subtle">{column.description}</p>
    </div>
  );
}

function ChangedColumn({ preview }: { preview: Preview }) {
  const { before, after, row_count, unconvertible, altered } = preview;
  const lost = unconvertible ?? 0;
  return (
    <>
      {before && after && (
        <div className="grid grid-cols-[minmax(0,1fr)_40px_minmax(0,1fr)] items-stretch">
          <ColumnBox when="Now" column={before} />
          <span className="grid place-items-center text-on-surface-subtle">
            <Icon name="arrow-right" />
          </span>
          <ColumnBox when="After" column={after} />
        </div>
      )}
      {!!row_count && (
        <div className="rounded-md border border-line px-[14px] py-lg text-body-sm">
          <p className="font-medium">
            {formatNumber(row_count - lost)} of {countOf(row_count, "value")} convert cleanly
          </p>
          <span aria-hidden="true" className="my-md flex h-sm overflow-hidden rounded-sm bg-line">
            <span
              className="bg-series-7"
              style={{ width: `${((row_count - lost) / row_count) * 100}%` }}
            />
            {lost > 0 && <span className="min-w-[3px] flex-1 bg-serious" />}
          </span>
          {lost > 0 && (
            <p className="text-on-surface-muted">
              {countOf(lost, "value")} can&apos;t be converted and will be left empty.
            </p>
          )}
          {!!altered && (
            <p className="text-on-surface-muted">
              {countOf(altered, "value")} will read differently, such as with fewer decimals.
            </p>
          )}
        </div>
      )}
    </>
  );
}

const cutWords = (shown: number, count: number | null): string | null => {
  if (!count || shown >= count) return null;
  return shown === 1
    ? `The first of ${countOf(count, "row")}.`
    : `The first ${shown} of ${countOf(count, "row")}.`;
};

function RowsBox({
  title,
  note,
  children,
}: {
  title: string;
  note: string | null;
  children: ReactNode;
}) {
  return (
    <div>
      <h3 className="mb-md font-medium">{title}</h3>
      <div className="overflow-x-auto rounded-md border border-line">{children}</div>
      {note && <p className="mt-sm text-caption text-on-surface-subtle">{note}</p>}
    </div>
  );
}

const nameOf = (row: PreviewRow): string =>
  row.key.map(({ value }) => formatValue(value)).join(" · ") || "Row";

const DIFFERENCE_COLOURS = { "+": "text-up", "−": "text-down" } as Partial<Record<string, string>>;

/** Each value as it's stored beside what the source says now. */
function ChangedRows({ preview }: { preview: Preview }) {
  const sample = preview.sample ?? [];
  const hasColumns = sample.some((row) => row.after.length > 1);
  const keys = sample[0]?.key.map(({ title }) => title).join(", ");
  return (
    <RowsBox
      title={`What would change in ${preview.table_title}`}
      note={cutWords(sample.length, preview.count)}
    >
      <table className="data-table min-w-[560px]">
        <thead>
          <tr>
            <th scope="col">{keys || "Row"}</th>
            {hasColumns && <th scope="col">Column</th>}
            <th scope="col" className="num">
              Stored now
            </th>
            <th scope="col" className="num">
              New value
            </th>
            <th scope="col" className="num">
              Difference
            </th>
          </tr>
        </thead>
        <tbody>
          {sample.flatMap((row) =>
            row.after.map((after, index) => {
              const before = row.before.find(({ title }) => title === after.title)?.value;
              const difference = formatDifference(before, after.value);
              return (
                <tr key={`${row.row_id}${after.title}`}>
                  {index === 0 && (
                    <th scope="row" rowSpan={row.after.length}>
                      {nameOf(row)}
                    </th>
                  )}
                  {hasColumns && <td className="text-on-surface-muted">{after.title}</td>}
                  <td className="num text-on-surface-muted">{formatValue(before)}</td>
                  <td className="num bg-warning-tint font-medium">{formatValue(after.value)}</td>
                  <td className={`num ${DIFFERENCE_COLOURS[difference?.[0] ?? ""] ?? ""}`}>
                    {difference ?? "—"}
                  </td>
                </tr>
              );
            }),
          )}
        </tbody>
      </table>
    </RowsBox>
  );
}

function DeletedRows({ preview }: { preview: Preview }) {
  const sample = preview.sample ?? [];
  return (
    <RowsBox
      title={`Rows that would be deleted from ${preview.table_title}`}
      note={cutWords(sample.length, preview.count)}
    >
      <table className="data-table">
        <thead>
          <tr>
            {sample[0]?.before.map(({ title }) => (
              <th key={title} scope="col">
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sample.map((row) => (
            <tr key={row.row_id}>
              {row.before.map(({ title, value }) => (
                <td key={title} className="figure">
                  {formatValue(value)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </RowsBox>
  );
}

function Removed({ preview }: { preview: Preview }) {
  const { archived_values, row_count, column_title } = preview;
  const values = column_title ? archived_values : null;
  return (
    <p className="text-body-sm text-on-surface-muted">
      {values !== null
        ? `${countOf(values, "stored value")} would go with the column.`
        : `${countOf(row_count ?? 0, "stored row")} would go with the table.`}{" "}
      They&apos;re kept in the run&apos;s history.
    </p>
  );
}

function SourceExcerpt({ operation: { excerpt, preview } }: { operation: Operation }) {
  if (!excerpt) return null;
  const { title, pages } = preview.section;
  return (
    <div>
      <h3 className="mb-md font-medium">What the source says</h3>
      <div className="overflow-hidden rounded-md border border-line">
        <p className="flex items-center gap-sm border-b border-line bg-surface-inset px-lg py-md text-caption text-on-surface-subtle">
          <Icon name="document" />
          {title}
          {pagesInWords(pages)}
        </p>
        <div className="max-h-[320px] overflow-auto p-lg text-caption text-on-surface-muted">
          <Markdown>{excerpt.text}</Markdown>
          {excerpt.is_cut_short && (
            <p className="mt-md text-on-surface-subtle">The rest of this part isn&apos;t shown.</p>
          )}
        </div>
      </div>
    </div>
  );
}
