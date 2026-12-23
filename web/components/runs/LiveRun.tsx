"use client";

import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { Page } from "@/components/shell/Page";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Countdown } from "@/components/ui/Countdown";
import { StatTile } from "@/components/ui/StatTile";
import { cancelRun } from "@/lib/api/runs";
import { useApproval } from "@/lib/hooks/useApprovals";
import { useNow } from "@/lib/hooks/useNow";
import { useReducedMotion } from "@/lib/hooks/useReducedMotion";
import { useStoredRows } from "@/lib/hooks/useRuns";
import { useRunStream } from "@/lib/hooks/useRunStream";
import type { StoredRows } from "@/lib/types/data";
import type { Run } from "@/lib/types/runs";
import { countOf, formatElapsed, formatNumber, formatTime } from "@/lib/utils/format";
import { logLines } from "@/lib/utils/run-log";
import { emptyView, runView, type RunView } from "@/lib/utils/run-view";
import { STATUS_NAMES, tookSeconds, triggerInWords } from "@/lib/utils/run-words";
import { formatValue, isFigure } from "@/lib/utils/values";
import { PlanList } from "./PlanList";
import { RunLog } from "./RunLog";
import { StatusChip } from "./RunStatus";
import { SourceDots } from "./SourceDots";

const SHOWN_LINES = 14;
const SHOWN_ROWS = 6;
const TYPED_MS = 14; // a letter
const WAVE_DOTS = 48;

type LiveRunProps = { run: Run; onChange: () => void; onCancelled: (run: Run) => void };

/** A run that is going: what Fumbo is doing now, its plan, its log and what it found. */
export function LiveRun({ run, onChange, onCancelled }: LiveRunProps) {
  const { events, isLost } = useRunStream(run.id, onChange);
  // A long log arrives as a burst; deferring lets the page skip to its end.
  const shown = useDeferredValue(events);
  const view = useMemo(() => shown.reduce(runView, emptyView(run)), [shown, run]);
  const lines = useMemo(() => logLines(shown, run.titles), [shown, run.titles]);
  const [isPaused, setIsPaused] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const status = view.lastSeq ? view.status : run.status;
  const isRunning = status === "running";
  const isStopping = run.cancel_requested_at !== null;

  return (
    <div data-paused={isPaused || undefined} className="contents">
      <Page
        crumbs={[{ label: "Runs", href: "/runs" }, { label: `${run.task.name} #${run.number}` }]}
        eyebrow={`Run #${run.number} · ${triggerInWords(run)}`}
        title={run.task.name}
        chip={<StatusChip run={{ ...run, status }} />}
        subtitle={<Elapsed run={run} />}
        actions={
          <>
            <Button
              variant="ghost"
              icon={isPaused ? "play" : "pause"}
              onClick={() => setIsPaused(!isPaused)}
            >
              {isPaused ? "Play animation" : "Pause animation"}
            </Button>
            {!isStopping && (
              <Button icon="stop" onClick={() => setIsCancelling(true)}>
                Cancel run
              </Button>
            )}
          </>
        }
      >
        {isLost && (
          <p role="alert" className="text-critical-text">
            Fumbo stopped sending what this run is doing. The run goes on. Reload the page to follow
            it again.
          </p>
        )}
        {run.approval_id && status === "awaiting_approval" && (
          <WaitingBanner approvalId={run.approval_id} />
        )}
        <div className="grid grid-cols-1 gap-lg lg:grid-cols-2">
          <NowCard
            view={view}
            now={
              isStopping
                ? "Stopping after this step"
                : view.lastSeq
                  ? view.now
                  : STATUS_NAMES[status]
            }
            isRunning={isRunning}
            isPaused={isPaused}
          />
          <Card>
            <SourceDots places={view.places} current={view.place} />
          </Card>
        </div>
        <div className="grid grid-cols-1 items-start gap-lg lg:grid-cols-[290px_minmax(0,1fr)] xl:grid-cols-[290px_minmax(0,1fr)_300px]">
          <Card title="Plan" subtitle="Made by Fumbo">
            <PlanList plan={view.plan} isGoing={isRunning} />
          </Card>
          <LiveLog lines={lines} />
          <div className="flex min-w-0 flex-col gap-lg lg:col-span-2 xl:col-span-1">
            <Counts counts={view.counts} />
            <LatestRows runId={run.id} stored={view.counts.added} />
          </div>
        </div>
        {isCancelling && (
          <ConfirmDialog
            title="Cancel this run?"
            confirmLabel="Cancel run"
            dismissLabel="Keep running"
            onClose={() => setIsCancelling(false)}
            onConfirm={async () => onCancelled(await cancelRun(run.id))}
          >
            <p>
              Fumbo stops after the step it is on. Rows already stored stay in place:{" "}
              <span className="figure text-on-surface">{countOf(view.counts.added, "row")}</span> so
              far. You can roll the run back afterwards to remove them.
            </p>
            {status === "awaiting_approval" && (
              <p className="text-body-sm">The changes waiting for approval are dropped.</p>
            )}
          </ConfirmDialog>
        )}
      </Page>
    </div>
  );
}

function Elapsed({ run }: { run: Run }) {
  const seconds = tookSeconds(run, useNow(run.started_at !== null));
  if (!run.started_at || seconds === null) {
    return <>It starts when the task&apos;s last run has finished and Fumbo is free.</>;
  }
  return (
    <>
      Started {formatTime(run.started_at)} ·{" "}
      <span className="figure">{formatElapsed(seconds)}</span>
    </>
  );
}

function WaitingBanner({ approvalId }: { approvalId: string }) {
  const { data: approval } = useApproval(approvalId);
  if (!approval) return null;
  const waiting = approval.operations.filter(({ status }) => status === "proposed").length;
  const changes = countOf(waiting, "change");
  return (
    <section
      aria-label="Waiting for a decision"
      className="flex animate-surface-enter flex-wrap items-center gap-lg rounded-md border border-warning bg-surface-card px-xl py-lg"
    >
      <span
        aria-hidden="true"
        className="grid size-[34px] place-items-center rounded-full bg-warning-tint"
      >
        <span className="size-[10px] rounded-sm bg-warning" />
      </span>
      <div className="min-w-[240px] flex-1">
        <p className="font-medium">
          {changes} {waiting === 1 ? "needs" : "need"} your decision
        </p>
        <p className="text-body-sm text-on-surface-muted">
          The run is paused. It carries on once {waiting === 1 ? "it's" : "they're"} decided
          {approval.seconds_left !== null && (
            <>
              , or treats {waiting === 1 ? "it" : "them"} as rejected in{" "}
              <Countdown key={approval.seconds_left} seconds={approval.seconds_left} />
            </>
          )}
          .
        </p>
      </div>
      <ButtonLink href={`/approvals/${approvalId}`} variant="primary">
        Review {changes}
      </ButtonLink>
    </section>
  );
}

type NowCardProps = { view: RunView; now: string; isRunning: boolean; isPaused: boolean };

function NowCard({ view, now, isRunning, isPaused }: NowCardProps) {
  const place = view.places.find(({ index }) => index === view.place);
  const { step } = view;
  const percent = step ? Math.round((step.done / step.of) * 100) : 0;
  return (
    <Card className="flex flex-col gap-lg">
      <p className="figure text-eyebrow text-on-surface-subtle uppercase">Now</p>
      <div className="min-h-[62px]">
        <p aria-live="polite" className="text-[22px] leading-tight font-medium tracking-tight">
          <Typed key={now} text={now} isStill={!isRunning || isPaused} />
        </p>
        <p className="mt-sm text-body-sm text-on-surface-subtle">
          {place ? `${place.title} · ${place.label}` : " "}
        </p>
      </div>
      <span aria-hidden="true" className="mt-auto flex h-lg items-center justify-between">
        {Array.from({ length: WAVE_DOTS }, (_, dot) => (
          <span
            key={dot}
            className={`size-xs rounded-full ${isRunning ? "animate-working-dots bg-accent" : "bg-line-strong"}`}
            style={{ animationDelay: `${(dot % 20) * 60}ms` }}
          />
        ))}
      </span>
      {step && (
        <div>
          <p className="mb-sm flex justify-between text-caption text-on-surface-subtle">
            <span>
              Step {step.number} of {step.of}
            </span>
            <span className="figure">{percent}%</span>
          </p>
          <span className="relative block h-xs overflow-hidden rounded-sm bg-line">
            <span
              className={`block h-full origin-left transition-transform duration-300 ${isRunning ? "bg-accent" : "bg-warning"}`}
              style={{ transform: `scaleX(${percent / 100})` }}
            />
            {isRunning && (
              <span className="absolute inset-y-0 left-0 w-2/5 animate-progress-sweep bg-accent-tint" />
            )}
          </span>
        </div>
      )}
    </Card>
  );
}

/** Words that are typed out. Give it the words as its key, so that new ones start over. */
function Typed({ text, isStill }: { text: string; isStill: boolean }) {
  const isReduced = useReducedMotion();
  const isAtOnce = isStill || isReduced;
  const [typed, setTyped] = useState(0);
  useEffect(() => {
    if (isAtOnce) return;
    const timer = setInterval(
      () =>
        setTyped((count) => {
          if (count >= text.length) clearInterval(timer);
          return count + 1;
        }),
      TYPED_MS,
    );
    return () => clearInterval(timer);
  }, [isAtOnce, text]);
  if (isAtOnce) return text;
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true">
        {text.slice(0, typed)}
        <span className="ml-xxs inline-block h-[20px] w-[9px] animate-caret bg-accent align-[-3px]" />
      </span>
    </>
  );
}

function LiveLog({ lines }: { lines: ReturnType<typeof logLines> }) {
  const [isWhole, setIsWhole] = useState(false);
  const isCut = lines.length > SHOWN_LINES;
  return (
    <Card
      isFlush
      title="Live log"
      subtitle={countOf(lines.length, "entry", "entries")}
      actions={
        isCut && (
          <Button variant="ghost" size="small" onClick={() => setIsWhole(!isWhole)}>
            {isWhole ? "Show the latest" : "Show the whole log"}
          </Button>
        )
      }
    >
      <div className="flex min-h-[420px] flex-col justify-end border-t border-line">
        <RunLog isLive lines={isWhole ? lines : lines.slice(-SHOWN_LINES)} />
      </div>
    </Card>
  );
}

function Counts({ counts }: { counts: RunView["counts"] }) {
  return (
    <div className="grid grid-cols-2 gap-gutter">
      <StatTile label="Rows added" value={formatNumber(counts.added)} />
      <StatTile
        label="Already stored"
        value={formatNumber(counts.stored)}
        note="skipped, not stored twice"
      />
      <StatTile label="Revised" value={formatNumber(counts.revised)} note="rows corrected" />
      <StatTile
        label="Need approval"
        value={formatNumber(counts.waiting)}
        note="rows waiting"
        isWarning={counts.waiting > 0}
      />
    </div>
  );
}

/** Say what a row is about, by its key, and its main figure. */
function rowInWords({ columns, rows }: StoredRows) {
  return rows.map((row) => {
    const cells = columns.map((column, index) => ({ column, value: row.values[index] }));
    const key = cells.filter(({ column }) => column.is_key);
    const figure = cells.find(({ column }) => !column.is_key && isFigure(column));
    return {
      id: row.id,
      name: (key.length ? key : cells.slice(0, 2))
        .map(({ column, value }) => formatValue(value, column))
        .join(" · "),
      figure: figure && formatValue(figure.value, figure.column),
    };
  });
}

function LatestRows({ runId, stored }: { runId: string; stored: number }) {
  const { data: tables = [] } = useStoredRows(runId, stored);
  const rows = tables
    .flatMap((table) => rowInWords(table).map((row) => ({ ...row, table: table.title })))
    .slice(0, SHOWN_ROWS);
  return (
    <Card isFlush title="Latest rows stored">
      {rows.length ? (
        <ul>
          {rows.map((row) => (
            <li
              key={`${row.table}${row.id}`}
              className="flex justify-between gap-lg border-t border-line px-[14px] py-[7px]"
            >
              <span className="min-w-0">
                <span className="block truncate text-caption text-on-surface-subtle">
                  {row.table}
                </span>
                <span className="block truncate">{row.name}</span>
              </span>
              {row.figure && <span className="figure shrink-0 self-end">{row.figure}</span>}
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-[14px] pb-lg text-on-surface-subtle">Nothing stored yet.</p>
      )}
    </Card>
  );
}
