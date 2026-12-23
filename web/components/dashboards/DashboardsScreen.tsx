"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, type ReactNode } from "react";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextField } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Empty, Loaded, Problem } from "@/components/ui/states";
import { createDashboard } from "@/lib/api/dashboards";
import { useDashboards } from "@/lib/hooks/useDashboards";
import { useForm } from "@/lib/hooks/useForm";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import type { DashboardSummary } from "@/lib/types/dashboards";
import { countOf, formatWhen } from "@/lib/utils/format";

/** Someone's own dashboards, and those shared with everyone. */
export function DashboardsScreen() {
  const { data, error, mutate } = useDashboards();
  const [isAdding, setIsAdding] = useState(false);
  const canShare = isAdmin(useSession());
  return (
    <Page
      crumbs={[{ label: "Dashboards" }]}
      title="Dashboards"
      subtitle="Your own layouts, and shared ones published by admins. Charts you pin from Ask land on My dashboard."
      actions={
        <Button variant="primary" icon="plus" onClick={() => setIsAdding(true)}>
          New dashboard
        </Button>
      }
    >
      <Loaded data={data} error={error} onRetry={mutate}>
        {(dashboards) => {
          const shared = dashboards.filter(({ scope }) => scope === "shared");
          // The view of a table is on the table's own page.
          const own = dashboards.filter(({ scope, table_id }) => scope === "personal" && !table_id);
          return (
            <>
              <Group
                title="Shared with everyone"
                hint={
                  canShare
                    ? "Publish one of yours to share it. Explorers see only the widgets built from tables they can access."
                    : undefined
                }
              >
                {shared.length ? (
                  <Cards dashboards={shared} />
                ) : (
                  <p className="text-body-sm text-on-surface-subtle">
                    Nothing is shared yet. Admins can publish theirs.
                  </p>
                )}
              </Group>
              <Group title="Yours">
                {own.length ? (
                  <Cards dashboards={own} />
                ) : (
                  <Empty title="You have no dashboards yet">
                    Make one, then add charts and tables to it from any data table.
                  </Empty>
                )}
              </Group>
            </>
          );
        }}
      </Loaded>
      {isAdding && <NewDashboardDialog onClose={() => setIsAdding(false)} />}
    </Page>
  );
}

type GroupProps = { title: string; hint?: string; children: ReactNode };

function Group({ title, hint, children }: GroupProps) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-lg">
      <div>
        <h2 id={id} className="text-title-sm">
          {title}
        </h2>
        {hint && <p className="text-caption text-on-surface-subtle">{hint}</p>}
      </div>
      {children}
    </section>
  );
}

function Cards({ dashboards }: { dashboards: DashboardSummary[] }) {
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,320px),1fr))] gap-gutter">
      {dashboards.map((dashboard) => (
        <li key={dashboard.id}>
          <Link
            href={`/dashboards/${dashboard.id}`}
            className="flex h-full items-start gap-md rounded-md border border-line bg-surface-card p-card-padding text-body-sm transition-colors hover:border-line-strong hover:bg-surface-card-hover"
          >
            <Icon name="dashboards" className="mt-xs text-on-surface-muted" />
            <span className="min-w-0">
              <span className="block text-title-sm break-words">{dashboard.title}</span>
              <span className="block text-caption text-on-surface-subtle">{about(dashboard)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function about({
  scope,
  author,
  widget_count,
  pinned_count,
  updated_at,
}: DashboardSummary): string {
  return [
    scope === "shared" && `By ${author}`,
    countOf(widget_count, "widget"),
    scope === "personal" && pinned_count > 0 && `${pinned_count} pinned from Ask`,
    `updated ${formatWhen(updated_at)}`,
  ]
    .filter(Boolean)
    .join(" · ");
}

function NewDashboardDialog({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const formId = useId();
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["title"],
    check: ({ title }) => ({ title: !title.trim() && "Give the dashboard a name." }),
    send: async ({ title }) => {
      const { id } = await createDashboard(title.trim());
      router.push(`/dashboards/${id}`);
    },
  });
  return (
    <Dialog
      title="New dashboard"
      onClose={onClose}
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" type="submit" form={formId} disabled={isBusy}>
            Create dashboard
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={onSubmit} className="flex flex-col gap-lg">
        <TextField
          label="Name"
          name="title"
          autoFocus
          maxLength={200}
          placeholder="Inflation watch"
          error={errors.title}
          hint="It starts empty, for you to add charts and tables to."
        />
        <Problem error={problem} />
      </form>
    </Dialog>
  );
}
