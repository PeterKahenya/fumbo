"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Sparkline } from "@/components/charts/Sparkline";
import { Page } from "@/components/shell/Page";
import { ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { Choices } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Empty, Loaded } from "@/components/ui/states";
import { useQueryResult, useTable, useTables } from "@/lib/hooks/useCatalogue";
import { useDebounced } from "@/lib/hooks/useDebounced";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import type { TableSummary } from "@/lib/types/catalogue";
import { rowsInWords, sparkQuery } from "@/lib/utils/catalogue-words";
import { countOf, formatNumber, formatWhen } from "@/lib/utils/format";

const VIEWS = [
  { value: "cards", label: "Cards" },
  { value: "list", label: "List" },
] as const;
const ALL = "all";

/** Every data table someone can see, to search and open. */
export function CatalogueScreen() {
  const [view, setView] = useState<(typeof VIEWS)[number]["value"]>("cards");
  const { data, error, mutate } = useTables();
  return (
    <Page
      crumbs={[{ label: "Data tables" }]}
      title="Data tables"
      subtitle="Everything stored that you can see. Descriptions are written by Fumbo and kept up to date as tables change."
      actions={<Choices label="View" options={VIEWS} value={view} onChange={setView} />}
    >
      <Loaded data={data} error={error} onRetry={mutate}>
        {(tables) => (tables.length ? <Catalogue tables={tables} view={view} /> : <NoTables />)}
      </Loaded>
    </Page>
  );
}

/** What to do when there is no table to see. */
export function NoTables() {
  if (isAdmin(useSession())) {
    return (
      <Empty
        title="No data tables yet"
        action={
          <ButtonLink href="/tasks/new" icon="plus">
            New task
          </ButtonLink>
        }
      >
        Fumbo creates tables as it reads. Add a task to start.
      </Empty>
    );
  }
  return (
    <Empty title="You can't see any data tables yet">Ask an admin to give you access to one.</Empty>
  );
}

function Catalogue({ tables, view }: { tables: TableSummary[]; view: "cards" | "list" }) {
  const [typed, setTyped] = useState("");
  const [source, setSource] = useState(ALL);
  const searched = useDebounced(typed.trim());
  const { data: found = tables } = useTables(searched);
  const sources = useMemo(() => {
    const tasks = new Map(tables.flatMap((table) => table.filled_by.map((t) => [t.id, t.name])));
    const inOrder = [...tasks].sort(([, a], [, b]) => a.localeCompare(b));
    return [{ value: ALL, label: "All sources" }].concat(
      inOrder.map(([value, label]) => ({ value, label })),
    );
  }, [tables]);
  const shown = found.filter(
    (table) => source === ALL || table.filled_by.some(({ id }) => id === source),
  );
  const isNarrowed = searched || source !== ALL;
  const rows = tables.reduce((sum, table) => sum + table.row_count, 0);

  return (
    <>
      <div className="flex flex-col gap-lg">
        <label className="relative block w-full max-w-[340px]">
          <Icon
            name="search"
            className="absolute top-1/2 left-[11px] -translate-y-1/2 text-on-surface-subtle"
          />
          <input
            type="search"
            aria-label="Search data tables"
            placeholder="Search by name or what it holds"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            className="h-input-height w-full rounded-sm border border-control-border bg-surface-inset pr-[10px] pl-[34px] text-body-sm placeholder:text-on-surface-subtle"
          />
        </label>
        {sources.length > 2 && (
          <Choices label="Source" options={sources} value={source} onChange={setSource} />
        )}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-md text-body-sm text-on-surface-subtle">
        <p>
          {`${countOf(tables.length, "table")} · ${countOf(rows, "row")}`}
          {isNarrowed && ` · ${formatNumber(shown.length)} shown`}
        </p>
        <Access tables={tables} />
      </div>
      {!shown.length ? (
        <Empty title={searched ? `No tables match “${searched}”` : "No tables from this source"}>
          Try a word from the description, like “rates” or “prices”.
        </Empty>
      ) : view === "cards" ? (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,320px),1fr))] gap-gutter">
          {shown.map((table) => (
            <li key={table.id}>
              <TableCard table={table} />
            </li>
          ))}
        </ul>
      ) : (
        <TableList tables={shown} />
      )}
    </>
  );
}

function Access({ tables }: { tables: TableSummary[] }) {
  if (!isAdmin(useSession())) return <p>Need another table? Ask an admin for access.</p>;
  const hidden = tables.filter(({ visibility }) => visibility === "granted").length;
  return (
    <p>
      {hidden > 0 &&
        `${countOf(hidden, "table")} ${hidden === 1 ? "is" : "are"} hidden from some explorers · `}
      <Link href="/access" className="text-on-surface hover:underline">
        Manage access
      </Link>
    </p>
  );
}

const fillers = (table: TableSummary): string => table.filled_by.map(({ name }) => name).join(", ");

function TableCard({ table }: { table: TableSummary }) {
  return (
    <Link
      href={`/visualize/${table.id}`}
      className="flex h-full flex-col gap-md rounded-md border border-line bg-surface-card p-card-padding text-body-sm transition-colors hover:border-line-strong hover:bg-surface-card-hover"
    >
      <span className="flex items-start gap-md">
        <Icon name="table" className="mt-xs text-on-surface-muted" />
        <span className="min-w-0 flex-1 text-title-sm break-words">{table.title}</span>
        {table.visibility === "granted" && <Chip icon="hidden">Hidden from explorers</Chip>}
      </span>
      <span className="line-clamp-3 text-on-surface-muted">{table.description}</span>
      {table.filled_by.length > 0 && (
        <span className="flex items-center gap-sm text-caption text-on-surface-subtle">
          <Icon name="runs" size={12} />
          <span className="truncate">Filled by {fillers(table)}</span>
        </span>
      )}
      <span className="mt-auto block h-[36px]">
        <Shape tableId={table.id} />
      </span>
      <span className="flex gap-lg border-t border-line pt-md text-caption text-on-surface-subtle">
        <span>{rowsInWords(table)}</span>
        <span>{countOf(table.column_count, "column")}</span>
        <span className="ml-auto">Updated {formatWhen(table.last_changed_at)}</span>
      </span>
    </Link>
  );
}

/** How a table's first figure went, month by month. A table without one shows nothing. */
function Shape({ tableId }: { tableId: string }) {
  const { data: table } = useTable(tableId);
  const query = useMemo(() => table && sparkQuery(table), [table]);
  const { data } = useQueryResult(query ?? null);
  const values = (data?.rows ?? [])
    .filter(([, value]) => value !== null)
    .map(([, value]) => Number(value))
    .reverse(); // the latest months come first
  return <Sparkline values={values} className="h-full animate-content-enter" />;
}

function TableList({ tables }: { tables: TableSummary[] }) {
  return (
    <Card isFlush>
      <div className="overflow-x-auto">
        <table className="data-table min-w-[900px]">
          <thead>
            <tr>
              <th scope="col">Table</th>
              <th scope="col">What it holds</th>
              <th scope="col" className="num">
                Rows
              </th>
              <th scope="col">Updated</th>
              <th scope="col">Filled by</th>
            </tr>
          </thead>
          <tbody>
            {tables.map((table) => (
              <tr key={table.id}>
                <th scope="row" className="font-medium">
                  <Link href={`/visualize/${table.id}`} className="hover:underline">
                    {table.title}
                  </Link>
                </th>
                <td className="max-w-[420px] truncate text-on-surface-muted">
                  {table.description}
                </td>
                <td className="num">{formatNumber(table.row_count)}</td>
                <td className="text-on-surface-muted">{formatWhen(table.last_changed_at)}</td>
                <td className="text-on-surface-muted">{fillers(table) || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
