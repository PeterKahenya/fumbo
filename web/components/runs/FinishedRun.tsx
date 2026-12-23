"use client";

import { useRouter } from "next/navigation";
import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import { Page } from "@/components/shell/Page";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/components/ui/Icon";
import { Loaded, Problem } from "@/components/ui/states";
import { StatTile } from "@/components/ui/StatTile";
import { planRollback } from "@/lib/api/rollbacks";
import { rerun, snapshotUrl } from "@/lib/api/runs";
import { useAction } from "@/lib/hooks/useAction";
import { isGoing, useRollback } from "@/lib/hooks/useRollback";
import { useRunEvents } from "@/lib/hooks/useRuns";
import type { Run, RunReport } from "@/lib/types/runs";
import {
  countOf,
  formatBytes,
  formatDateTime,
  formatElapsed,
  formatNumber,
} from "@/lib/utils/format";
import { logLines } from "@/lib/utils/run-log";
import { emptyView, runView } from "@/lib/utils/run-view";
import { tookSeconds, triggerInWords } from "@/lib/utils/run-words";
import { Decisions } from "./Decisions";
import { PlanList } from "./PlanList";
import { RollbackBanner, RollbackDialog } from "./Rollback";
import { DownloadLog, RunLog } from "./RunLog";
import { StatusChip } from "./RunStatus";

/** A run that has ended: what it changed, what people decided, and its log. */
export function FinishedRun({ run, onChange }: { run: Run; onChange: () => void }) {
  const router = useRouter();
  const events = useRunEvents(run.id);
  const { data: rollback, mutate: readRollback } = useRollback(run.rollback?.id ?? null);
  const [openedId, setOpenedId] = useState<string | null>(null);
  const again = useAction(async () => {
    const next = await rerun(run.id);
    router.push(`/runs/${next.id}`);
  });
  const isOpen = rollback?.status === "planning" || rollback?.status === "awaiting_confirmation";
  const undo = useAction(async () =>
    // One that was planned and left open is taken up again: a run has one at a time.
    setOpenedId(rollback && isOpen ? rollback.id : (await planRollback(run.id)).id),
  );
  const isRollingBack = !!rollback && isGoing(rollback) && rollback.status !== "planning";
  const readAgain = useEffectEvent(() => {
    onChange();
    void events.mutate();
  });
  const wasRollingBack = useRef(false);
  useEffect(() => {
    if (wasRollingBack.current && !isRollingBack) readAgain(); // its status and log are new
    wasRollingBack.current = isRollingBack;
  }, [isRollingBack]);
  const canRollBack = run.status !== "rolled_back" && run.started_at !== null && !isRollingBack;
  const at = run.started_at ?? run.queued_at;

  return (
    <Page
      crumbs={[{ label: "Runs", href: "/runs" }, { label: `${run.task.name} #${run.number}` }]}
      eyebrow={`Run #${run.number} · ${triggerInWords(run)} · ${formatDateTime(at)}`}
      title={run.task.name}
      chip={<StatusChip run={run} />}
      subtitle={<Facts run={run} />}
      actions={
        <>
          {!run.task.is_deleted && (
            <>
              <ButtonLink href={`/tasks/${run.task.id}`}>Open task</ButtonLink>
              <Button icon="re-run" disabled={again.isBusy} onClick={again.run}>
                Re-run
              </Button>
            </>
          )}
          {canRollBack && (
            <Button icon="undo" disabled={undo.isBusy} onClick={undo.run}>
              Roll back run
            </Button>
          )}
        </>
      }
    >
      <Problem error={again.problem ?? undo.problem} />
      {run.status === "failed" && <Failure run={run} />}
      {run.status === "cancelled" && (
        <p className="text-on-surface-muted">
          {run.cancelled_by ? `Cancelled by ${run.cancelled_by}.` : "Cancelled."}{" "}
          {run.started_at
            ? "What it had stored is kept until the run is rolled back."
            : "It never started, so nothing changed."}
        </p>
      )}
      {!openedId && <RollbackBanner run={run} onLook={undo.run} />}
      {run.summary && (
        <>
          <Totals report={run.summary} />
          {run.summary.source_unchanged && (
            <p className="text-on-surface-muted">
              The source hadn&apos;t changed since the last run, so there was nothing to read.
            </p>
          )}
        </>
      )}
      <div className="grid grid-cols-1 items-start gap-lg xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-lg">
          {run.summary && (
            <TableChanges
              report={run.summary}
              title={
                run.status === "failed"
                  ? "Changes made before it stopped"
                  : "What changed, table by table"
              }
            />
          )}
          {events.data && <Decisions events={events.data} />}
          {run.status === "failed" && events.data && <PlanSoFar run={run} events={events.data} />}
        </div>
        <Loaded data={events.data} error={events.error} onRetry={events.mutate}>
          {(all) => <Log run={run} events={all} />}
        </Loaded>
      </div>
      {openedId && (
        <RollbackDialog
          run={run}
          rollbackId={openedId}
          onClose={() => setOpenedId(null)}
          onSettled={() => {
            onChange();
            void readRollback();
          }}
        />
      )}
    </Page>
  );
}

function Facts({ run }: { run: Run }) {
  const seconds = tookSeconds(run);
  const { source } = run;
  return (
    <span className="flex flex-wrap gap-section-gap">
      {seconds !== null && (
        <span className="flex items-center gap-sm">
          <Icon name="clock" />
          Took {formatElapsed(seconds)}
        </span>
      )}
      {source && (
        <a
          href={snapshotUrl(source.id)}
          title="Download exactly what this run read"
          className="flex min-w-0 items-center gap-sm hover:text-on-surface hover:underline"
        >
          <Icon name={source.kind === "file" ? "document" : "web-page"} />
          <span className="truncate">{source.origin_uri}</span> · {formatBytes(source.size_bytes)}
        </a>
      )}
    </span>
  );
}

function Failure({ run }: { run: Run }) {
  return (
    <section className="flex gap-lg rounded-md border border-critical bg-surface-card px-xl py-lg">
      <Icon name="warning" size={15} className="mt-xs text-critical-text" />
      <div>
        <h2 className="text-title-sm">Why it stopped</h2>
        <p className="text-on-surface-muted">{run.error ?? "Fumbo couldn't finish this run."}</p>
      </div>
    </section>
  );
}

function Totals({ report }: { report: RunReport }) {
  const { tables, revisions } = report;
  const sum = (name: "inserted" | "updated" | "deleted" | "already_stored") =>
    tables.reduce((total, table) => total + table[name], 0);
  const filled = tables.filter((table) => table.inserted).length;
  const created = tables.filter((table) => table.change === "created");
  const columns = tables
    .filter((table) => table.change !== "created")
    .flatMap((table) => table.columns.filter((column) => column.change === "created"));
  return (
    <div className="grid grid-cols-2 gap-gutter md:grid-cols-3 xl:grid-cols-6">
      <StatTile
        label="Rows added"
        value={formatNumber(sum("inserted"))}
        note={filled ? `to ${countOf(filled, "table")}` : "none"}
      />
      <StatTile
        label="Rows updated"
        value={formatNumber(sum("updated"))}
        note={
          revisions.applied ? `${countOf(revisions.applied, "revised figure")}` : "none revised"
        }
      />
      <StatTile label="Rows deleted" value={formatNumber(sum("deleted"))} />
      <StatTile
        label="Already stored"
        value={formatNumber(sum("already_stored"))}
        note="skipped, not stored twice"
      />
      <StatTile
        label="Tables created"
        value={formatNumber(created.length)}
        note={created.map((table) => table.title).join(", ") || "none"}
      />
      <StatTile
        label="Columns added"
        value={formatNumber(columns.length)}
        note={columns.map((column) => column.title).join(", ") || "none"}
      />
    </div>
  );
}

const COLUMN_CHANGES: Record<string, string> = {
  created: "Added",
  changed: "Changed",
  removed: "Removed",
};

function structureWords({ change, columns }: RunReport["tables"][number]): string {
  if (change === "created") return "New table";
  if (change === "removed") return "Table removed";
  const words = columns.map((column) => `${COLUMN_CHANGES[column.change]} ${column.title}`);
  if (change === "changed") words.unshift("New wording");
  return words.join(" · ") || "No change";
}

function TableChanges({ report, title }: { report: RunReport; title: string }) {
  if (!report.tables.length) {
    return (
      <Card title={title}>
        <p className="text-on-surface-subtle">No table was changed.</p>
      </Card>
    );
  }
  return (
    <Card isFlush title={title}>
      <div className="overflow-x-auto">
        <table className="data-table min-w-[640px]">
          <thead>
            <tr>
              <th scope="col">Table</th>
              <th scope="col" className="num">
                Added
              </th>
              <th scope="col" className="num">
                Updated
              </th>
              <th scope="col" className="num">
                Deleted
              </th>
              <th scope="col">Structure</th>
            </tr>
          </thead>
          <tbody>
            {report.tables.map((table) => (
              <tr key={table.table_id}>
                <th scope="row" className="font-medium">
                  {table.title}
                </th>
                {[table.inserted, table.updated, table.deleted].map((count, index) => (
                  <td key={index} className={`num ${count ? "" : "text-on-surface-subtle"}`}>
                    {formatNumber(count)}
                  </td>
                ))}
                <td className="whitespace-normal text-on-surface-muted">{structureWords(table)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

type LogProps = { run: Run; events: Parameters<typeof logLines>[0] };

function PlanSoFar({ run, events }: LogProps) {
  const { plan } = useMemo(() => events.reduce(runView, emptyView(run)), [events, run]);
  if (!plan.length) return null;
  return (
    <Card title="Plan" subtitle="As far as it got">
      <PlanList plan={plan} isGoing={false} />
    </Card>
  );
}

function Log({ run, events }: LogProps) {
  const lines = useMemo(() => logLines(events, run.titles), [events, run.titles]);
  return (
    <Card
      isFlush
      title="Log"
      actions={<DownloadLog lines={lines} name={`${run.task.name} ${run.number}`} />}
    >
      <div className="max-h-[720px] overflow-y-auto border-t border-line">
        <RunLog lines={lines} />
      </div>
    </Card>
  );
}
