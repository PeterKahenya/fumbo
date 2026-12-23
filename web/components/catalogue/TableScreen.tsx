"use client";

import Link from "next/link";
import { Fragment, useState } from "react";
import { AddViewsDialog } from "@/components/dashboards/AddViewsDialog";
import { WidgetGrid } from "@/components/dashboards/WidgetGrid";
import { Page } from "@/components/shell/Page";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Logo } from "@/components/ui/Logo";
import { Empty, Loaded, Loading } from "@/components/ui/states";
import { Tabs } from "@/components/ui/Tabs";
import { useTable, useTableHistory, useTableView } from "@/lib/hooks/useCatalogue";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import type { Table, TableHistory } from "@/lib/types/catalogue";
import { holdsInWords, rowsInWords, tableRunInWords } from "@/lib/utils/catalogue-words";
import { countOf, formatWhen } from "@/lib/utils/format";
import { Rows } from "./RowsTable";

const TABLES = { label: "Data tables", href: "/visualize" };
const TABS = [
  { value: "overview", label: "Overview" },
  { value: "rows", label: "Rows" },
  { value: "columns", label: "Columns" },
  { value: "history", label: "History" },
] as const;
type Tab = (typeof TABS)[number]["value"];

/** One data table: what Fumbo makes of it, its rows, its columns and how it came about. */
export function TableScreen({ id }: { id: string }) {
  const { data: table, error, mutate } = useTable(id);
  if (!table) {
    return (
      <Page crumbs={[TABLES, { label: "Data table" }]} title="Data table">
        <Loaded data={table} error={error} onRetry={mutate}>
          {() => null}
        </Loaded>
      </Page>
    );
  }
  return <TablePage table={table} />;
}

function TablePage({ table }: { table: Table }) {
  const canManage = isAdmin(useSession());
  const [tab, setTab] = useState<Tab>("overview");
  const [isAdding, setIsAdding] = useState(false);
  const history = useTableHistory(table.id, canManage);
  return (
    <Page
      crumbs={[TABLES, { label: table.title }]}
      title={table.title}
      subtitle={
        <>
          <p className="max-w-[820px] text-body-md text-on-surface-muted">{table.description}</p>
          <Facts table={table} history={history.data} />
        </>
      }
      actions={
        <>
          <ButtonLink href={`/interact?table=${table.id}`} icon="ask">
            Ask about this table
          </ButtonLink>
          <Button variant="primary" icon="plus" onClick={() => setIsAdding(true)}>
            Add to a dashboard
          </Button>
        </>
      }
    >
      <Tabs
        label="About this table"
        tabs={TABS.filter(({ value }) => canManage || value !== "history")}
        value={tab}
        onChange={setTab}
      >
        {tab === "overview" && <Overview table={table} />}
        {tab === "rows" && (
          <>
            <p className="text-body-sm text-on-surface-subtle">
              Point at any value to see where it came from.
            </p>
            <Card isFlush>
              <Rows tableId={table.id} title={table.title} total={table} />
            </Card>
          </>
        )}
        {tab === "columns" && <Columns table={table} history={history.data} />}
        {tab === "history" && (
          <Loaded data={history.data} error={history.error} onRetry={history.mutate}>
            {(found) => <History history={found} />}
          </Loaded>
        )}
      </Tabs>
      {isAdding && <AddViewsDialog table={table} onClose={() => setIsAdding(false)} />}
    </Page>
  );
}

const LINK = "text-on-surface hover:underline";

function Facts({ table, history }: { table: Table; history: TableHistory | undefined }) {
  const canOpen = isAdmin(useSession());
  const latest = history?.runs.find(({ is_undone }) => !is_undone)?.run;
  return (
    <ul
      aria-label="About this table"
      className="mt-md flex flex-wrap gap-x-lg gap-y-xs text-caption text-on-surface-subtle"
    >
      <li>{rowsInWords(table)}</li>
      <li>{countOf(table.column_count, "column")}</li>
      {table.filled_by.length > 0 && (
        <li>
          {"Filled by "}
          <Listed
            items={table.filled_by.map(({ id, name }) => ({
              name,
              href: canOpen ? `/tasks/${id}` : null,
            }))}
          />
        </li>
      )}
      <li>
        {`Updated ${formatWhen(table.last_changed_at)}`}
        {latest && (
          <>
            {" by "}
            <Link href={`/runs/${latest.id}`} className={LINK}>
              run #{latest.number}
            </Link>
          </>
        )}
      </li>
      {table.related.length > 0 && (
        <li>
          {"Linked to "}
          <Listed
            items={distinct(table.related).map(({ id, title }) => ({
              name: title,
              href: `/visualize/${id}`,
            }))}
          />
        </li>
      )}
    </ul>
  );
}

const distinct = (related: Table["related"]) => [
  ...new Map(related.map((one) => [one.id, one])).values(),
];

function Listed({ items }: { items: { name: string; href: string | null }[] }) {
  return items.map(({ name, href }, index) => (
    <Fragment key={href ?? name}>
      {index > 0 && (index === items.length - 1 ? " and " : ", ")}
      {href ? (
        <Link href={href} className={LINK}>
          {name}
        </Link>
      ) : (
        name
      )}
    </Fragment>
  ));
}

function Overview({ table }: { table: Table }) {
  const { data, error, mutate } = useTableView(table.id);
  return (
    <>
      <Loaded data={data} error={error} onRetry={mutate} loading={<Choosing />}>
        {(view) => (
          <>
            <p className="flex items-center gap-md text-body-sm text-on-surface-subtle">
              <Logo markOnly className="h-[13px]" />
              Fumbo picked these views for the data in this table. Change them on a dashboard.
            </p>
            {view.widgets.length ? (
              <WidgetGrid dashboardId={view.id} widgets={view.widgets} />
            ) : (
              <Empty title="Nothing to draw yet">Its rows are under Rows.</Empty>
            )}
          </>
        )}
      </Loaded>
      {table.related.length > 0 && (
        <section aria-labelledby="related" className="flex flex-col gap-lg">
          <h2 id="related" className="text-title-sm">
            Related tables
          </h2>
          <div className="grid grid-cols-1 gap-gutter lg:grid-cols-2">
            {table.related.map(({ id, title, description, column_title, direction }) => (
              <Link
                key={`${id} ${direction} ${column_title}`}
                href={`/visualize/${id}`}
                className="rounded-md border border-line bg-surface-card p-card-padding text-body-sm transition-colors hover:border-line-strong hover:bg-surface-card-hover"
              >
                <span className="flex items-baseline justify-between gap-lg">
                  <span className="text-title-sm">{title}</span>
                  <span className="shrink-0 text-caption text-on-surface-subtle">
                    {`linked by ${column_title}`}
                  </span>
                </span>
                <span className="mt-xs line-clamp-2 block text-on-surface-muted">
                  {description}
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function Choosing() {
  return (
    <div className="flex flex-col gap-lg">
      <p role="status" className="text-body-sm text-on-surface-subtle">
        Fumbo is choosing charts that suit this table
      </p>
      <Loading />
    </div>
  );
}

type WithHistory = { table: Table; history: TableHistory | undefined };

function Columns({ table, history }: WithHistory) {
  const canOpen = isAdmin(useSession());
  const added = new Map(history?.columns.map((one) => [one.column_id, one]));
  return (
    <Card isFlush>
      <div className="overflow-x-auto">
        <table className="data-table min-w-[640px]">
          <thead>
            <tr>
              <th scope="col">Column</th>
              <th scope="col">Holds</th>
              <th scope="col">Meaning</th>
              {canOpen && <th scope="col">Added by</th>}
            </tr>
          </thead>
          <tbody>
            {table.columns.map((column) => {
              const by = added.get(column.id);
              return (
                <tr key={column.id}>
                  <th scope="row" className="font-medium">
                    {column.title}
                  </th>
                  <td className="text-on-surface-muted">{holdsInWords(column)}</td>
                  <td className="!whitespace-normal text-on-surface-muted">{column.description}</td>
                  {canOpen && (
                    <td className="text-on-surface-muted">
                      {by ? (
                        <>
                          <Link href={`/runs/${by.run.id}`} className={`figure ${LINK}`}>
                            #{by.run.number}
                          </Link>
                          {` · ${formatWhen(by.at)}`}
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function History({ history }: { history: TableHistory }) {
  if (!history.runs.length) {
    return <Empty title="No history yet">Runs that change this table are listed here.</Empty>;
  }
  return (
    <Card isFlush>
      <div className="overflow-x-auto">
        <table className="data-table min-w-[640px]">
          <thead>
            <tr>
              <th scope="col">Run</th>
              <th scope="col">Task</th>
              <th scope="col">When</th>
              <th scope="col">What it did to this table</th>
              <th scope="col">
                <span className="sr-only">Whether it was undone</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {history.runs.map((entry) => (
              <tr key={entry.run.id} className={entry.is_undone ? "text-on-surface-subtle" : ""}>
                <td className="figure">
                  <Link href={`/runs/${entry.run.id}`} className={LINK}>
                    #{entry.run.number}
                  </Link>
                </td>
                <td>{entry.run.task.name}</td>
                <td className="text-on-surface-muted">{formatWhen(entry.at)}</td>
                <td className="!whitespace-normal">{tableRunInWords(entry)}</td>
                <td>{entry.is_undone && <span>Rolled back</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
