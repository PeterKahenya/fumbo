"use client";

import Link from "next/link";
import { useId, type ReactNode } from "react";
import { NoTables } from "@/components/catalogue/CatalogueScreen";
import { WidgetGrid } from "@/components/dashboards/WidgetGrid";
import { StatusMark, WorkingDots } from "@/components/runs/RunStatus";
import { Page } from "@/components/shell/Page";
import { ButtonLink } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Icon } from "@/components/ui/Icon";
import { Empty, Loaded } from "@/components/ui/states";
import { useHome } from "@/lib/hooks/useHome";
import { useNow } from "@/lib/hooks/useNow";
import { useSession } from "@/lib/providers/AppProviders";
import type { TimeRange } from "@/lib/types/dashboards";
import type { Activity, Home, RecentTable } from "@/lib/types/home";
import type { RunStatus } from "@/lib/types/runs";
import {
  countOf,
  daysAgo,
  formatDateTime,
  formatLongDate,
  formatNumber,
  formatTime,
  formatWhen,
  greeting,
} from "@/lib/utils/format";
import { activityInWords, lastChangeInWords, updatedThisWeek } from "@/lib/utils/home-words";
import { readable } from "@/lib/utils/run-log";

const LISTED_DASHBOARDS = 5;
const RANGE_NAMES: Record<TimeRange, string | null> = {
  "1m": "Last month",
  "3m": "Last 3 months",
  "6m": "Last 6 months",
  "1y": "Last 12 months",
  "2y": "Last 2 years",
  all: null,
};

/** Where everyone starts: the figures that matter, and what changed lately. */
export function HomeScreen() {
  const { data: home, error, mutate } = useHome();
  const { name } = useSession();
  const now = useNow(false);
  // Until someone has a name, their email stands in for it, and that's no way to greet anyone.
  const first = name.includes("@") ? "" : `, ${name.split(" ")[0]}`;
  const range = home?.dashboard && RANGE_NAMES[home.dashboard.time_range];
  return (
    <Page
      crumbs={[{ label: "Home" }]}
      title={`${greeting(now)}${first}`}
      subtitle={[
        formatLongDate(now),
        home?.recent_tables.length && updatedThisWeek(home.recent_tables, now),
      ]
        .filter(Boolean)
        .join(" · ")}
      actions={
        home?.dashboard && (
          <>
            {range && <Chip icon="calendar">{range}</Chip>}
            <ButtonLink href={`/dashboards/${home.dashboard.id}`} icon="dashboards">
              {`Open ${home.dashboard.title}`}
            </ButtonLink>
          </>
        )
      }
    >
      <Loaded data={home} error={error} onRetry={mutate}>
        {(loaded) => <HomeContent home={loaded} />}
      </Loaded>
    </Page>
  );
}

function HomeContent({ home }: { home: Home }) {
  const { dashboard, recent_tables, dashboards, admin } = home;
  if (!recent_tables.length && !admin) return <NoTables />;
  return (
    <>
      {admin && <Now {...admin} />}
      {dashboard ? (
        <WidgetGrid dashboardId={dashboard.id} widgets={dashboard.widgets} canAsk />
      ) : (
        admin && <NoDashboard />
      )}
      <div className="grid grid-cols-1 items-start gap-gutter lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
        {recent_tables.length ? <RecentTables tables={recent_tables} /> : <NoTables />}
        {admin ? (
          <ActivityList activity={admin.activity} />
        ) : (
          <div className="flex flex-col gap-gutter">
            <OwnDashboards dashboards={dashboards} />
            <AskAbout />
          </div>
        )}
      </div>
    </>
  );
}

function NoDashboard() {
  return (
    <Empty
      title="No dashboard here yet"
      action={<ButtonLink href="/settings">Choose a dashboard</ButtonLink>}
    >
      Publish a dashboard, then choose it in Settings, and everyone sees its charts here.
    </Empty>
  );
}

// --- What is going on, for admins ----------------------------------------------------------

type AdminHome = NonNullable<Home["admin"]>;

const CARD =
  "flex min-w-0 items-center gap-lg rounded-md border border-line bg-surface-card px-[14px] py-lg text-body-sm transition-colors hover:border-line-strong hover:bg-surface-card-hover";

/** What is going, and what waits for someone. */
function Now({ active_runs, approvals, unhandled_files }: AdminHome) {
  // A run that waits for a decision is counted with the approvals.
  const live = active_runs.filter(({ run }) => run.status === "running");
  if (!live.length && !approvals.count && !unhandled_files.count) return null;
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,260px),1fr))] gap-gutter">
      {live.map((active) => (
        <LiveRun key={active.run.id} {...active} />
      ))}
      {approvals.count > 0 && (
        <Waiting
          href="/approvals"
          mark={<StatusMark status="awaiting_approval" />}
          title={`${countOf(approvals.count, "approval")} waiting`}
        >
          {approvals.soonest_expires_at &&
            `The first closes ${closingTime(approvals.soonest_expires_at)}`}
        </Waiting>
      )}
      {unhandled_files.count > 0 && (
        <Waiting
          href="/tasks"
          mark={<Icon name="file" className="text-on-surface-muted" />}
          title={`${countOf(unhandled_files.count, "file")} ${unhandled_files.count === 1 ? "matches" : "match"} no task`}
        >
          {unhandled_files.latest_name}
        </Waiting>
      )}
    </div>
  );
}

const closingTime = (at: string): string =>
  daysAgo(at) === 0 ? `at ${formatTime(at)}` : formatDateTime(at);

function LiveRun({ run, progress }: AdminHome["active_runs"][number]) {
  const step = progress && Math.min(progress.done + 1, progress.total);
  return (
    <Link href={`/runs/${run.id}`} className={`relative overflow-hidden sm:col-span-2 ${CARD}`}>
      <StatusMark status="running" />
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-sm font-medium">
          <span className="truncate">{run.task.name} is running</span>
          <WorkingDots />
        </span>
        <span className="block truncate text-caption text-on-surface-subtle">
          {progress
            ? [
                `Step ${step} of ${progress.total}`,
                progress.current && readable(progress.current, {}),
              ]
                .filter(Boolean)
                .join(" · ")
            : "Getting ready"}
        </span>
      </span>
      {progress && (
        <span aria-hidden="true" className="flex gap-xs max-sm:hidden">
          {Array.from({ length: progress.total }, (_, index) => (
            <span
              key={index}
              className={`size-[6px] rounded-full ${index < progress.done ? "bg-accent" : "border border-axis"}`}
            />
          ))}
        </span>
      )}
      <span className="flex shrink-0 items-center gap-sm">
        Watch live <Icon name="arrow-right" size={13} />
      </span>
      <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-px overflow-hidden">
        <span className="absolute inset-y-0 left-0 w-2/5 animate-progress-sweep bg-accent" />
      </span>
    </Link>
  );
}

type WaitingProps = { href: string; mark: ReactNode; title: string; children: ReactNode };

function Waiting({ href, mark, title, children }: WaitingProps) {
  return (
    <Link href={href} className={CARD}>
      {mark}
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium">{title}</span>
        <span className="block truncate text-caption text-on-surface-subtle">{children}</span>
      </span>
      <Icon name="chevron-right" className="shrink-0 text-on-surface-subtle" />
    </Link>
  );
}

// --- What changed lately -------------------------------------------------------------------

type SectionProps = {
  title: string;
  /** Where the rest is. */
  more?: { href: string; label: string };
  children: ReactNode;
};

function Section({ title, more, children }: SectionProps) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className="min-w-0 overflow-hidden rounded-md border border-line bg-surface-card text-body-sm"
    >
      <header className="flex items-center justify-between gap-lg px-[14px] py-lg">
        <h2 id={id} className="text-title-sm">
          {title}
        </h2>
        {more && (
          <Link href={more.href} className="text-caption text-on-surface-muted hover:underline">
            {more.label}
          </Link>
        )}
      </header>
      {children}
    </section>
  );
}

function RecentTables({ tables }: { tables: RecentTable[] }) {
  return (
    <Section
      title="Recently updated tables"
      more={{ href: "/visualize", label: "All data tables" }}
    >
      <div className="overflow-x-auto">
        <table aria-label="Recently updated tables" className="data-table">
          <thead>
            <tr>
              <th scope="col">Table</th>
              <th scope="col">Filled by</th>
              <th scope="col" className="num">
                Rows
              </th>
              <th scope="col">Last change</th>
              <th scope="col" className="num">
                Updated
              </th>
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
                <td className="text-on-surface-muted">
                  {table.filled_by.map(({ name }) => name).join(", ") || "—"}
                </td>
                <td className="num">{`${table.row_count_is_estimate ? "~" : ""}${formatNumber(table.row_count)}`}</td>
                <td className="text-on-surface-muted">{lastChangeInWords(table.last_change)}</td>
                <td className="num text-on-surface-subtle">{formatWhen(table.last_changed_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

const ROW = "flex items-start gap-[10px] border-t border-line px-[14px] py-[9px]";

const MARK_OF: Record<Exclude<Activity["kind"], "started">, RunStatus> = {
  waiting: "awaiting_approval",
  completed: "completed",
  failed: "failed",
  cancelled: "cancelled",
  rolled_back: "rolled_back",
};

function ActivityList({ activity }: { activity: Activity[] }) {
  return (
    <Section title="Activity" more={{ href: "/runs", label: "All runs" }}>
      {activity.length ? (
        <ul>
          {activity.map((one) => (
            <li key={`${one.run.id} ${one.kind} ${one.at}`}>
              <Link
                href={`/runs/${one.run.id}`}
                className={`${ROW} transition-colors hover:bg-surface-card-hover`}
              >
                <span className="mt-[6px] grid w-[14px] shrink-0 place-items-center">
                  {one.kind === "started" ? (
                    <span aria-hidden="true" className="size-[7px] rounded-full bg-accent" />
                  ) : (
                    <StatusMark status={MARK_OF[one.kind]} />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block break-words">{activityInWords(one)}</span>
                  {one.detail && (
                    <span className="line-clamp-2 block text-caption break-words text-on-surface-subtle">
                      {one.detail}
                    </span>
                  )}
                </span>
                <span className="figure shrink-0 text-figure-sm text-on-surface-subtle">
                  {formatWhen(one.at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="border-t border-line p-[14px] text-on-surface-subtle">
          Nothing has run yet. Runs appear here when a task starts.
        </p>
      )}
    </Section>
  );
}

// --- For explorers -------------------------------------------------------------------------

function OwnDashboards({ dashboards }: { dashboards: Home["dashboards"] }) {
  const listed = dashboards.filter(({ table_id }) => !table_id).slice(0, LISTED_DASHBOARDS);
  return (
    <Section title="Your dashboards" more={{ href: "/dashboards", label: "All dashboards" }}>
      {listed.length ? (
        <ul>
          {listed.map(({ id, title, scope, author, widget_count }) => (
            <li key={id}>
              <Link
                href={`/dashboards/${id}`}
                className={`${ROW} transition-colors hover:bg-surface-card-hover`}
              >
                <Icon name="dashboards" className="mt-xs text-on-surface-muted" />
                <span className="min-w-0">
                  <span className="block break-words">{title}</span>
                  <span className="block text-caption text-on-surface-subtle">
                    {`${scope === "shared" ? `Shared by ${author}` : "Only you"} · ${countOf(widget_count, "widget")}`}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="border-t border-line p-[14px] text-on-surface-subtle">
          You have none yet. Make one from the charts of any data table.
        </p>
      )}
    </Section>
  );
}

function AskAbout() {
  return (
    <Section title="Ask about the data">
      <div className="flex flex-col items-start gap-lg px-[14px] pb-[14px]">
        <p className="text-on-surface-muted">
          Plain questions get answers as charts, tables and figures.
        </p>
        <ButtonLink href="/interact" icon="ask">
          Ask a question
        </ButtonLink>
      </div>
    </Section>
  );
}
