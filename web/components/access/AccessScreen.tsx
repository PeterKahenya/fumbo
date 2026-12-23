"use client";

import Link from "next/link";
import { useState } from "react";
import { Page } from "@/components/shell/Page";
import { Avatar } from "@/components/ui/Avatar";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Toggle } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Empty, Loaded, Problem } from "@/components/ui/states";
import { getAccess, setAccess } from "@/lib/api/access";
import { setVisibility } from "@/lib/api/catalogue";
import { useAccess } from "@/lib/hooks/useAccess";
import { useAction } from "@/lib/hooks/useAction";
import { useTables } from "@/lib/hooks/useCatalogue";
import { useSettings } from "@/lib/hooks/useSettings";
import { showToast } from "@/lib/stores/ui-store";
import type { ExplorerAccess } from "@/lib/types/access";
import type { TableSummary } from "@/lib/types/catalogue";
import { countOf } from "@/lib/utils/format";

/** Which data tables each explorer can see. */
export function AccessScreen() {
  const access = useAccess();
  const tables = useTables();
  const { data: settings } = useSettings();
  const data = access.data && tables.data && { explorers: access.data, tables: tables.data };
  const reload = () => Promise.all([access.mutate(), tables.mutate()]);
  return (
    <Page
      crumbs={[{ label: "Access" }]}
      title="Access"
      subtitle="Choose which data tables each explorer can see: on dashboards, in search and in Ask. Admins and the superuser see everything."
      actions={
        settings && (
          <Link
            href="/settings"
            className="text-body-sm text-on-surface-muted hover:text-on-surface hover:underline"
          >
            {`New tables: ${settings.new_table_visibility === "all" ? "visible to all explorers" : "hidden until granted"}`}
          </Link>
        )
      }
    >
      <Loaded data={data} error={access.error ?? tables.error} onRetry={reload}>
        {({ explorers, tables }) => {
          if (!explorers.length) {
            return (
              <Empty title="No explorers yet">
                Explorers appear here once the superuser adds them or they sign up.
              </Empty>
            );
          }
          if (!tables.length) {
            return (
              <Empty title="No data tables yet">
                Tables appear here as Fumbo creates them, to choose who sees each one.
              </Empty>
            );
          }
          return <Matrix explorers={explorers} tables={tables} onSaved={reload} />;
        }}
      </Loaded>
    </Page>
  );
}

/** What was changed but not saved: who sees a table, by its ID, and each explorer's own access. */
type Draft = { open: Record<string, boolean>; granted: Record<string, boolean> };
const NOTHING: Draft = { open: {}, granted: {} };
const keyOf = (explorer: ExplorerAccess, table: TableSummary) => `${explorer.id} ${table.id}`;

type MatrixProps = {
  explorers: ExplorerAccess[];
  tables: TableSummary[];
  onSaved: () => Promise<unknown>;
};

function Matrix({ explorers, tables, onSaved }: MatrixProps) {
  const [draft, setDraft] = useState(NOTHING);
  const wasOpen = (table: TableSummary) => table.visibility === "all";
  const wasGranted = (explorer: ExplorerAccess, table: TableSummary) =>
    explorer.table_ids.includes(table.id);
  const isOpen = (table: TableSummary) => draft.open[table.id] ?? wasOpen(table);
  const isGranted = (explorer: ExplorerAccess, table: TableSummary) =>
    draft.granted[keyOf(explorer, table)] ?? wasGranted(explorer, table);
  const isRegranted = (explorer: ExplorerAccess, table: TableSummary) =>
    isGranted(explorer, table) !== wasGranted(explorer, table);

  const changedTables = tables.filter((table) => isOpen(table) !== wasOpen(table));
  const changes =
    changedTables.length +
    explorers.reduce(
      (sum, explorer) => sum + tables.filter((table) => isRegranted(explorer, table)).length,
      0,
    );

  const { run, isBusy, problem, clear } = useAction(async () => {
    try {
      // Access first, so that nobody loses a table for a moment while it's being closed.
      const now = await getAccess(); // another admin may have changed the rest since
      for (const explorer of explorers) {
        const changed = tables.filter((table) => isRegranted(explorer, table));
        if (!changed.length) continue;
        const had = now.find(({ id }) => id === explorer.id)?.table_ids ?? [];
        const kept = had.filter((id) => !changed.some((table) => table.id === id));
        const given = changed.filter((table) => isGranted(explorer, table)).map(({ id }) => id);
        await setAccess(explorer.id, [...kept, ...given]);
      }
      for (const table of changedTables) {
        await setVisibility(table.id, isOpen(table) ? "all" : "granted");
      }
    } finally {
      await onSaved(); // what was saved before a refusal doesn't count as a change any more
    }
    setDraft(NOTHING);
    showToast("Access saved.");
  });

  return (
    <>
      <Card isFlush>
        <div className="max-h-[70dvh] overflow-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col" className="left-0 !z-[3] min-w-[200px]">
                  Explorer
                </th>
                {tables.map((table) => (
                  <th key={table.id} scope="col" className="!h-auto !py-md align-bottom">
                    <span className="flex min-w-[96px] flex-col items-center gap-sm text-center tracking-normal whitespace-normal normal-case">
                      <span className="line-clamp-2 max-w-[120px]" title={table.title}>
                        {table.title}
                      </span>
                      <Toggle
                        label={`Every explorer can see ${table.title}`}
                        isOn={isOpen(table)}
                        onChange={(isOn) =>
                          setDraft((now) => ({ ...now, open: { ...now.open, [table.id]: isOn } }))
                        }
                      />
                      <span className="font-normal">{isOpen(table) ? "Everyone" : "Chosen"}</span>
                    </span>
                  </th>
                ))}
                <th scope="col" className="num">
                  Sees
                </th>
              </tr>
            </thead>
            <tbody>
              {explorers.map((explorer) => (
                <tr key={explorer.id}>
                  <th scope="row" className="sticky left-0 z-[2] bg-surface-card">
                    <span className="flex items-center gap-md">
                      <Avatar name={explorer.name} />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{explorer.name}</span>
                        {explorer.email !== explorer.name && (
                          <span className="block truncate text-caption text-on-surface-subtle">
                            {explorer.email}
                          </span>
                        )}
                      </span>
                    </span>
                  </th>
                  {tables.map((table) => (
                    <td key={table.id} className="!text-center">
                      <input
                        type="checkbox"
                        aria-label={`${explorer.name} can see ${table.title}`}
                        title={isOpen(table) ? "Every explorer can see it" : undefined}
                        checked={isOpen(table) || isGranted(explorer, table)}
                        disabled={isOpen(table)}
                        onChange={(event) => {
                          const { checked } = event.target;
                          const granted = { [keyOf(explorer, table)]: checked };
                          setDraft((now) => ({ ...now, granted: { ...now.granted, ...granted } }));
                        }}
                        className={`size-[16px] cursor-pointer rounded-sm align-middle accent-accent disabled:cursor-default disabled:opacity-40 ${isRegranted(explorer, table) ? "ring-2 ring-warning/60" : ""}`}
                      />
                    </td>
                  ))}
                  <td className="num text-on-surface-muted">
                    {`${tables.filter((table) => isOpen(table) || isGranted(explorer, table)).length} of ${tables.length}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="flex gap-md rounded-md border border-line bg-surface-card px-card-padding py-lg text-body-sm">
        <Icon name="dashboards" className="mt-xs text-on-surface-muted" />
        <div>
          <p className="font-medium">Shared dashboards follow these choices</p>
          <p className="text-on-surface-subtle">
            An explorer who can&apos;t see a table won&apos;t see the charts built from it. The rest
            of the dashboard still shows.
          </p>
        </div>
      </div>
      {changes > 0 && (
        <div className="sticky bottom-xl z-10 flex animate-surface-enter flex-wrap items-center gap-lg rounded-md border border-line-strong bg-surface-panel px-xl py-[10px] text-body-sm shadow-popover">
          <span className="font-medium">{countOf(changes, "unsaved change")}</span>
          {problem ? (
            <Problem error={problem} />
          ) : (
            <span className="text-on-surface-subtle">
              Explorers see the change on their next action.
            </span>
          )}
          <span className="ml-auto flex gap-md">
            <Button
              variant="ghost"
              disabled={isBusy}
              onClick={() => {
                setDraft(NOTHING);
                clear();
              }}
            >
              Discard
            </Button>
            <Button variant="primary" disabled={isBusy} onClick={run}>
              Save access
            </Button>
          </span>
        </div>
      )}
    </>
  );
}
