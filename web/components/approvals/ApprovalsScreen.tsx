"use client";

import Link from "next/link";
import { Page } from "@/components/shell/Page";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Countdown } from "@/components/ui/Countdown";
import { Empty, Loaded } from "@/components/ui/states";
import { useApprovals } from "@/lib/hooks/useApprovals";
import { useSettings } from "@/lib/hooks/useSettings";
import type { ApprovalSummary, ChangeSummary } from "@/lib/types/approvals";
import { approvalTitle, kindLabel } from "@/lib/utils/approval-words";
import { countOf, formatSpan, formatWhen } from "@/lib/utils/format";
import { runTitle } from "@/lib/utils/run-words";
import { KindLabel, Outcome, Quote } from "./Outcome";

export function ApprovalsScreen() {
  const { pages, error, mutate, hasMore, showMore, isReading } = useApprovals();
  const { data: settings } = useSettings();
  const wait = settings ? formatSpan(settings.approval_timeout_minutes * 60) : "the time you set";
  return (
    <Page
      crumbs={[{ label: "Approvals" }]}
      title="Approvals"
      subtitle={`Changes Fumbo wants to make that need a person. If nobody decides within ${wait}, the change is treated as rejected and the run carries on without it.`}
    >
      <Loaded data={pages} error={error} onRetry={mutate}>
        {(read) => {
          const approvals = read.flatMap((page) => page.approvals);
          const waiting = approvals.filter(({ status }) => status === "pending");
          const closed = approvals.filter(({ status }) => status !== "pending");
          return (
            <>
              {waiting.length ? (
                <div className="grid grid-cols-1 items-start gap-lg lg:grid-cols-2">
                  {waiting.map((approval) => (
                    <WaitingCard key={approval.id} approval={approval} />
                  ))}
                </div>
              ) : (
                <Empty title="Nothing is waiting for a decision">
                  New tables, changed or removed columns, and edits to stored figures appear here
                  before Fumbo makes them.
                </Empty>
              )}
              {closed.length > 0 && <Decided approvals={closed} />}
              {hasMore && (
                <Button className="self-center" disabled={isReading} onClick={showMore}>
                  Show older approvals
                </Button>
              )}
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}

function WaitingCard({ approval }: { approval: ApprovalSummary }) {
  const { run, changes, seconds_left } = approval;
  const undecided = changes.filter(({ status }) => status === "proposed").length;
  return (
    <section
      aria-label={runTitle(run)}
      className="flex min-w-0 flex-col rounded-md border border-line bg-surface-card"
    >
      <header className="flex items-start justify-between gap-lg p-card-padding">
        <div className="min-w-0">
          <h2 className="flex items-center gap-md text-headline-md">
            <span aria-hidden="true" className="size-[8px] shrink-0 rounded-sm bg-warning" />
            <span className="truncate">{run.task.name}</span>
            <span className="figure text-body-sm font-normal text-on-surface-subtle">
              #{run.number}
            </span>
          </h2>
          <p className="text-body-sm text-on-surface-subtle">
            {countOf(undecided, "change")} to decide. The run is paused until then.
          </p>
        </div>
        {seconds_left !== null && (
          <p className="shrink-0 text-right">
            <span className="block text-[20px] leading-tight">
              <Countdown key={seconds_left} seconds={seconds_left} />
            </span>
            <span className="text-label-sm font-normal text-on-surface-subtle">
              left, then treated as rejected
            </span>
          </p>
        )}
      </header>
      <ul className="border-t border-line">
        {changes.map((change) => (
          <li
            key={change.id}
            className="flex flex-wrap items-center gap-md border-b border-line px-card-padding py-[10px] text-body-sm"
          >
            <KindLabel change={change} />
            <span className="min-w-0 flex-1 break-words">{approvalTitle(change)}</span>
            {change.status !== "proposed" && <Outcome status={change.status} />}
          </li>
        ))}
      </ul>
      <div className="flex justify-end p-lg">
        <ButtonLink href={`/approvals/${approval.id}`} variant="primary">
          Review
        </ButtonLink>
      </div>
    </section>
  );
}

function Decided({ approvals }: { approvals: ApprovalSummary[] }) {
  return (
    <Card isFlush title="Decided">
      <div className="overflow-x-auto">
        <table className="data-table min-w-[960px]">
          <thead>
            <tr>
              <th scope="col">Change</th>
              <th scope="col">Kind</th>
              <th scope="col">Task and run</th>
              <th scope="col">Decision</th>
              <th scope="col">By</th>
              <th scope="col" className="num">
                When
              </th>
            </tr>
          </thead>
          <tbody>
            {approvals.flatMap((approval) =>
              approval.changes.map((change) => (
                <DecidedRow key={change.id} approval={approval} change={change} />
              )),
            )}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function DecidedRow({ approval, change }: { approval: ApprovalSummary; change: ChangeSummary }) {
  const at = change.decided_at ?? approval.resolved_at;
  return (
    <tr>
      <th scope="row" className="whitespace-normal">
        <Link href={`/approvals/${approval.id}`} className="font-medium hover:underline">
          {approvalTitle(change)}
        </Link>
        {change.feedback && <Quote>{change.feedback}</Quote>}
        {change.status === "timed_out" && (
          <p className="text-on-surface-subtle">Nobody decided in time, so it was not made</p>
        )}
      </th>
      <td className="text-on-surface-muted">{kindLabel(change)}</td>
      <td className="text-on-surface-muted">
        <Link href={`/runs/${approval.run.id}`} className="hover:underline">
          {runTitle(approval.run)}
        </Link>
      </td>
      <td>
        <Outcome status={change.status} />
      </td>
      <td className="text-on-surface-muted">{change.decided_by ?? "—"}</td>
      <td className="num text-on-surface-subtle">{at ? formatWhen(at) : "—"}</td>
    </tr>
  );
}
