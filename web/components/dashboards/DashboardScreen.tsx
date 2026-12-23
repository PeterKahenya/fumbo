"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Choices, Switch } from "@/components/ui/fields";
import { Empty, Loaded, Problem } from "@/components/ui/states";
import {
  changeDashboard,
  deleteDashboard,
  publishDashboard,
  removeWidget,
  unpublishDashboard,
} from "@/lib/api/dashboards";
import { useAction } from "@/lib/hooks/useAction";
import { useDashboard } from "@/lib/hooks/useDashboards";
import { useSession } from "@/lib/providers/AppProviders";
import { useDashboardStore } from "@/lib/stores/dashboard-store";
import { showToast } from "@/lib/stores/ui-store";
import { isAdmin } from "@/lib/types/auth";
import type { Dashboard, DashboardChange, TimeRange } from "@/lib/types/dashboards";
import { countOf, formatWhen } from "@/lib/utils/format";
import { AddViewsDialog } from "./AddViewsDialog";
import { WidgetGrid } from "./WidgetGrid";

const DASHBOARDS = { label: "Dashboards", href: "/dashboards" };
const RANGES: { value: TimeRange; label: string }[] = [
  { value: "1m", label: "1M" },
  { value: "3m", label: "3M" },
  { value: "6m", label: "6M" },
  { value: "1y", label: "1Y" },
  { value: "2y", label: "2Y" },
  { value: "all", label: "All" },
];

/** One dashboard, to read or arrange. */
export function DashboardScreen({ id }: { id: string }) {
  const { data: dashboard, error, mutate } = useDashboard(id);
  if (!dashboard) {
    return (
      <Page crumbs={[DASHBOARDS, { label: "Dashboard" }]} title="Dashboard">
        <Loaded data={dashboard} error={error} onRetry={mutate}>
          {() => null}
        </Loaded>
      </Page>
    );
  }
  return <DashboardPage dashboard={dashboard} reload={mutate} />;
}

type DashboardPageProps = {
  dashboard: Dashboard;
  /** Read it again, or keep what the service answered to a change. */
  reload: (now?: Dashboard, options?: { revalidate: boolean }) => Promise<unknown>;
};

function DashboardPage({ dashboard, reload }: DashboardPageProps) {
  const router = useRouter();
  const canShare = isAdmin(useSession());
  const { id, title, widgets, scope, can_edit, hidden_widget_count } = dashboard;
  const [isEditing, setIsEditing] = useState(false);
  const [open, setOpen] = useState<"add" | "delete" | null>(null);
  const [range, setRange] = useState<TimeRange>();
  const { places, problem: unsaved, move, save, drop, forget } = useDashboardStore();
  const close = () => setOpen(null);
  const isShared = scope === "shared";

  useEffect(
    () => () => {
      void save();
      forget();
    },
    [save, forget],
  );

  const change = useAction(async (changes: DashboardChange) =>
    reload(await changeDashboard(id, changes), { revalidate: false }),
  );
  const remove = useAction(async (widgetId: string) => {
    await removeWidget(id, widgetId);
    drop(widgetId);
    await reload();
  });
  const share = useAction(async (isOn: boolean) => {
    if (isOn) {
      await reload(await publishDashboard(id), { revalidate: false });
      showToast("Shared. Everyone sees it, limited to the tables they can access.");
      return;
    }
    await unpublishDashboard(id);
    showToast("Not shared any more. Only its author sees it.");
    await reload();
  });

  async function finish(): Promise<void> {
    await save();
    if (useDashboardStore.getState().problem) return;
    await reload();
    forget();
    setIsEditing(false);
    showToast("Layout saved.");
  }

  function pickRange(picked: TimeRange): void {
    setRange(picked);
    if (isEditing) void change.run({ time_range: picked });
  }

  return (
    <Page
      crumbs={[DASHBOARDS, { label: title }]}
      title={title}
      chip={<Chip>{isShared ? "Shared with everyone" : "Only you"}</Chip>}
      subtitle={
        <>
          <p>{`${isShared ? `By ${dashboard.author} · updated` : "Updated"} ${formatWhen(dashboard.updated_at)}`}</p>
          {hidden_widget_count > 0 && (
            <p>
              {hidden_widget_count === 1
                ? "1 widget isn't shown because it uses a table you can't see."
                : `${countOf(hidden_widget_count, "widget")} aren't shown because they use tables you can't see.`}
            </p>
          )}
        </>
      }
      actions={
        <>
          <Choices
            label="Time range"
            options={RANGES}
            value={range ?? dashboard.time_range}
            onChange={pickRange}
          />
          {canShare && can_edit && (
            <div className="[&>div]:items-center [&>div]:gap-md [&>div]:py-0">
              <Switch label="Shared" isOn={isShared} onChange={share.run} />
            </div>
          )}
          {can_edit &&
            (isEditing ? (
              <Button variant="primary" onClick={finish}>
                Done
              </Button>
            ) : (
              <Button icon="edit" onClick={() => setIsEditing(true)}>
                Edit layout
              </Button>
            ))}
        </>
      }
    >
      <Problem error={unsaved ?? change.problem ?? remove.problem ?? share.problem} />
      {isEditing && (
        <EditBar
          dashboard={dashboard}
          onChange={change.run}
          onAdd={() => setOpen("add")}
          onDelete={() => setOpen("delete")}
        />
      )}
      {widgets.length ? (
        <WidgetGrid
          dashboardId={id}
          widgets={widgets}
          range={range}
          places={places}
          editing={
            isEditing
              ? {
                  onMove: (moved) => move(id, moved),
                  onRemove: (widget) => remove.run(widget.id),
                }
              : undefined
          }
        />
      ) : (
        <Empty
          title="Nothing on this dashboard yet"
          action={
            can_edit &&
            !isEditing && (
              <Button variant="primary" icon="plus" onClick={() => setIsEditing(true)}>
                Add charts and tables
              </Button>
            )
          }
        >
          Add charts and tables from any data table, or pin them from an answer in Ask.
        </Empty>
      )}
      {open === "add" && (
        <AddViewsDialog dashboard={dashboard} onClose={close} onAdded={() => reload()} />
      )}
      {open === "delete" && (
        <ConfirmDialog
          title="Delete this dashboard?"
          confirmLabel="Delete dashboard"
          dismissLabel="Keep dashboard"
          onClose={close}
          onConfirm={async () => {
            await deleteDashboard(id);
            showToast("Dashboard deleted.");
            router.push("/dashboards");
          }}
        >
          <p>
            {`${title} and its layout are deleted${isShared ? " for everyone" : ""}. The data tables it shows aren't touched.`}
          </p>
        </ConfirmDialog>
      )}
    </Page>
  );
}

type EditBarProps = {
  dashboard: Dashboard;
  onChange: (change: DashboardChange) => Promise<boolean>;
  onAdd: () => void;
  onDelete: () => void;
};

/** What can be changed about a dashboard besides where things are. */
function EditBar({ dashboard, onChange, onAdd, onDelete }: EditBarProps) {
  const { title, scope, is_default } = dashboard;
  const [name, setName] = useState(title);

  function rename(): void {
    const now = name.trim();
    if (!now) setName(title);
    else if (now !== title) void onChange({ title: now });
  }

  return (
    <div className="flex flex-col gap-md rounded-md border border-line bg-surface-card p-lg text-body-sm">
      <div className="flex flex-wrap items-center gap-md">
        <Button icon="plus" onClick={onAdd}>
          Add a chart or table
        </Button>
        <input
          aria-label="Name of this dashboard"
          value={name}
          maxLength={200}
          onChange={(event) => setName(event.target.value)}
          onBlur={rename}
          onKeyDown={(event) => {
            if (event.key === "Enter") event.currentTarget.blur();
          }}
          className="h-control-height w-[260px] max-w-full rounded-sm border border-control-border bg-surface-inset px-[10px]"
        />
        {scope === "personal" &&
          (is_default ? (
            <span className="text-on-surface-subtle">Charts pinned from Ask land here.</span>
          ) : (
            <Button variant="ghost" icon="pin" onClick={() => onChange({ is_default: true })}>
              Pin from Ask to this one
            </Button>
          ))}
        <Button variant="ghost" icon="delete" className="ml-auto" onClick={onDelete}>
          Delete dashboard
        </Button>
      </div>
      <p className="text-caption text-on-surface-subtle">
        Drag widgets by their handle to move them. Changes save as you go.
      </p>
    </div>
  );
}
