"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { SelectField, TextField } from "@/components/ui/fields";
import { Loaded, Loading, Problem } from "@/components/ui/states";
import { addWidget, createDashboard } from "@/lib/api/dashboards";
import { useAction } from "@/lib/hooks/useAction";
import { useTables, useTableView } from "@/lib/hooks/useCatalogue";
import { useDashboards } from "@/lib/hooks/useDashboards";
import { showToast } from "@/lib/stores/ui-store";
import type { TableRef } from "@/lib/types/catalogue";
import type { DashboardSummary, NewWidget, Widget } from "@/lib/types/dashboards";
import { widgetSpec } from "@/lib/types/widgets";
import { countOf } from "@/lib/utils/format";

const ALL_ROWS = "rows";

type AddViewsDialogProps = {
  onClose: () => void;
  /** The table to take views from; without it, one is chosen here. */
  table?: TableRef;
  /** The dashboard to put them on; without it, one is chosen or made here. */
  dashboard?: Pick<DashboardSummary, "id" | "title">;
  onAdded?: () => unknown;
};

/** Put views of a table on a dashboard: those Fumbo picked for it, or all its rows. */
export function AddViewsDialog({ onClose, table, dashboard, onAdded }: AddViewsDialogProps) {
  const { data: tables } = useTables();
  const { data: dashboards } = useDashboards();
  const [chosenTable, setChosenTable] = useState("");
  const [chosenDashboard, setChosenDashboard] = useState("");
  const [name, setName] = useState("");
  /** The dashboard that was made here, so that trying again doesn't make a second one. */
  const [made, setMade] = useState<Pick<DashboardSummary, "id" | "title"> | null>(null);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());

  const source = table ?? tables?.find(({ id }) => id === chosenTable);
  const { data: view, error, mutate } = useTableView(source?.id ?? null);
  const own = dashboards?.filter(({ scope, table_id }) => scope === "personal" && !table_id) ?? [];
  const target = dashboard ?? made ?? own.find(({ id }) => id === chosenDashboard);
  const isReady = picked.size > 0 && source && (target || name.trim());

  const { run, isBusy, problem } = useAction(async () => {
    const on = target ?? (await createDashboard(name.trim()));
    if (!target) setMade(on);
    for (const [key, widget] of toAdd(source!, view?.widgets ?? [], picked)) {
      await addWidget(on.id, widget);
      setPicked((now) => new Set([...now].filter((id) => id !== key)));
    }
    await onAdded?.();
    showToast(`Added to ${on.title}.`);
    onClose();
  });

  function flip(id: string): void {
    const next = new Set(picked);
    if (!next.delete(id)) next.add(id);
    setPicked(next);
  }

  return (
    <Dialog
      title={dashboard ? "Add a chart or table" : "Add to a dashboard"}
      onClose={onClose}
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!isReady || isBusy} onClick={run}>
            {picked.size ? `Add ${countOf(picked.size, "view")}` : "Add"}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-xl">
        {!table && (
          <SelectField
            label="Data table"
            value={chosenTable}
            onChange={(event) => {
              setChosenTable(event.target.value);
              setPicked(new Set());
            }}
          >
            <option value="">Choose a data table</option>
            {tables?.map(({ id, title }) => (
              <option key={id} value={id}>
                {title}
              </option>
            ))}
          </SelectField>
        )}
        {source && (
          <fieldset className="flex flex-col gap-md">
            <legend className="mb-md text-label-md text-on-surface-muted">What to show</legend>
            <Loaded
              data={view}
              error={error}
              onRetry={mutate}
              loading={<Loading rows={2} label="Fumbo is choosing charts that suit this table" />}
            >
              {({ widgets }) =>
                widgets
                  .filter(({ spec }) => !isRows(spec))
                  .map(({ id, title }) => (
                    <Pick key={id} label={title} isOn={picked.has(id)} onFlip={() => flip(id)} />
                  ))
              }
            </Loaded>
            <Pick label="All its rows" isOn={picked.has(ALL_ROWS)} onFlip={() => flip(ALL_ROWS)} />
          </fieldset>
        )}
        {!dashboard && !made && own.length > 0 && (
          <SelectField
            label="Dashboard"
            value={chosenDashboard}
            onChange={(event) => setChosenDashboard(event.target.value)}
          >
            <option value="">A new dashboard</option>
            {own.map(({ id, title }) => (
              <option key={id} value={id}>
                {title}
              </option>
            ))}
          </SelectField>
        )}
        {!target && (
          <TextField
            label="Name of the new dashboard"
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        )}
        <Problem error={problem} />
      </div>
    </Dialog>
  );
}

const isRows = (spec: unknown): boolean => widgetSpec.safeParse(spec).data?.kind === "raw_rows";

/** The widgets to add, each with what was picked for it. */
function toAdd(
  table: TableRef,
  widgets: Widget[],
  picked: ReadonlySet<string>,
): [string, NewWidget][] {
  const added = widgets.flatMap(({ id, title, spec }): [string, NewWidget][] => {
    const checked = widgetSpec.safeParse(spec);
    return picked.has(id) && checked.success ? [[id, { title, spec: checked.data }]] : [];
  });
  if (picked.has(ALL_ROWS)) {
    const spec = { kind: "raw_rows", table_id: table.id } as const;
    added.push([ALL_ROWS, { title: table.title, spec }]);
  }
  return added;
}

type PickProps = { label: string; isOn: boolean; onFlip: () => void };

function Pick({ label, isOn, onFlip }: PickProps) {
  return (
    <label className="flex cursor-pointer items-center gap-md rounded-sm border border-line bg-surface-card px-lg py-md text-body-sm hover:bg-surface-card-hover">
      <input type="checkbox" checked={isOn} onChange={onFlip} className="accent-accent" />
      <span className="min-w-0 break-words">{label}</span>
    </label>
  );
}
