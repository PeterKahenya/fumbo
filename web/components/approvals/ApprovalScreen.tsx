"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { Page } from "@/components/shell/Page";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Countdown } from "@/components/ui/Countdown";
import { TextArea } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Loaded, Problem } from "@/components/ui/states";
import { decide } from "@/lib/api/approvals";
import { useAction } from "@/lib/hooks/useAction";
import { useApproval } from "@/lib/hooks/useApprovals";
import type { Approval, Decision, Operation } from "@/lib/types/approvals";
import { kindLabel, operationTitle } from "@/lib/utils/approval-words";
import { countOf, formatTime, formatTimeOfDay } from "@/lib/utils/format";
import { runTitle } from "@/lib/utils/run-words";
import { ChangeDetail } from "./ChangeDetail";
import { Outcome, Quote } from "./Outcome";

const APPROVALS = { label: "Approvals", href: "/approvals" };

/** The changes a run waits for, each decided on its own. */
export function ApprovalScreen({ id }: { id: string }) {
  const { data: approval, error, mutate } = useApproval(id);
  if (approval) {
    return (
      <Review
        approval={approval}
        onDecide={async (operationId, decision) => {
          try {
            await mutate(await decide(id, operationId, decision), { revalidate: false });
          } catch (problem) {
            await mutate(); // someone else may have been first
            throw problem;
          }
        }}
      />
    );
  }
  return (
    <Page crumbs={[APPROVALS, { label: "Approval" }]} title="Approval">
      <Loaded data={approval} error={error} onRetry={mutate}>
        {() => null}
      </Loaded>
    </Page>
  );
}

const isUndecided = ({ status }: Operation): boolean => status === "proposed";

type ReviewProps = {
  approval: Approval;
  onDecide: (operationId: string, decision: Decision) => Promise<void>;
};

function Review({ approval, onDecide }: ReviewProps) {
  const { run, operations, seconds_left, status } = approval;
  // What someone is reading only changes when they ask: another admin may decide it meanwhile,
  // and the next change mustn't slip under their pointer.
  const [pickedId, setPickedId] = useState(() => operations.find(isUndecided)?.id);
  const { run: send, isBusy, problem, clear } = useAction(onDecide);
  const current = operations.find(({ id }) => id === pickedId) ?? operations[0];
  const next = operations.find((one) => isUndecided(one) && one !== current);
  const decided = operations.filter((operation) => !isUndecided(operation)).length;
  const isOpen = status === "pending";

  return (
    <Page
      crumbs={[APPROVALS, { label: runTitle(run) }]}
      eyebrow={`Approval · run #${run.number} · asked at ${formatTimeOfDay(approval.requested_at)}`}
      title={`${run.task.name} wants to make ${countOf(operations.length, "change")}`}
      subtitle={
        isOpen
          ? "The run is paused while you decide. Each change is decided on its own."
          : undefined
      }
      actions={
        isOpen &&
        seconds_left !== null && (
          <p className="text-body-sm text-on-surface-subtle">
            Treated as rejected in{" "}
            <span className="text-on-surface">
              <Countdown key={seconds_left} seconds={seconds_left} />
            </span>
          </p>
        )
      }
    >
      {!isOpen && <Closed approval={approval} />}
      <Problem error={problem} />
      <div className="grid grid-cols-1 items-start gap-[14px] lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="flex flex-col gap-md">
          {operations.map((operation, index) => (
            <Tab
              key={operation.id}
              operation={operation}
              position={`${index + 1} of ${operations.length}`}
              isCurrent={operation === current}
              onPick={() => {
                setPickedId(operation.id);
                clear();
              }}
            />
          ))}
          <p className="flex justify-between px-xxs text-caption text-on-surface-subtle">
            <span>
              {decided} of {operations.length} decided
            </span>
            <Link href={`/runs/${run.id}`} className="hover:text-on-surface hover:underline">
              Open the run
            </Link>
          </p>
        </div>
        {current && (
          <section className="min-w-0 rounded-md border border-line bg-surface-card px-[22px] py-[20px]">
            <ChangeDetail operation={current} />
            <div className="mt-section-gap border-t border-line pt-xl">
              {isOpen && isUndecided(current) ? (
                <Decide
                  key={current.id}
                  isBusy={isBusy}
                  onDecide={async (decision) => {
                    if (await send(current.id, decision)) setPickedId(next?.id);
                  }}
                />
              ) : (
                <div className="flex flex-wrap items-start justify-between gap-lg">
                  <WhatWasDecided operation={current} />
                  {isOpen && next && (
                    <Button
                      onClick={() => {
                        setPickedId(next.id);
                        clear();
                      }}
                    >
                      Next change
                    </Button>
                  )}
                </div>
              )}
            </div>
          </section>
        )}
      </div>
    </Page>
  );
}

function Closed({ approval: { status, operations, run } }: { approval: Approval }) {
  const many = operations.length;
  const words =
    status === "timed_out"
      ? `Nobody decided in time, so ${many === 1 ? "the change counts" : "what was left counts"} as rejected`
      : status === "cancelled"
        ? `The run was cancelled before ${operations.some(({ status }) => status === "approved" || status === "rejected") ? "everything was" : "anyone"} decided`
        : `${many === 1 ? "Decided" : many === 2 ? "Both decided" : `All ${many} decided`}. The run is carrying on`;
  return (
    <section
      role="status"
      className="flex animate-surface-enter flex-wrap items-center gap-lg rounded-md border border-line bg-surface-card px-xl py-lg"
    >
      <Icon
        name={status === "decided" ? "check" : "clock"}
        size={15}
        className="text-on-surface-muted"
      />
      <p className="flex-1 font-medium">{words}</p>
      <ButtonLink href={`/runs/${run.id}`} variant="primary">
        {status === "cancelled" ? "Open the run" : "Watch the run"}
      </ButtonLink>
    </section>
  );
}

type TabProps = {
  operation: Operation;
  position: string;
  isCurrent: boolean;
  onPick: () => void;
};

function Tab({ operation, position, isCurrent, onPick }: TabProps) {
  const { kind, status, preview } = operation;
  return (
    <button
      type="button"
      aria-pressed={isCurrent}
      onClick={onPick}
      className={`flex w-full flex-col gap-sm rounded-md border p-lg text-left transition-colors ${isCurrent ? "border-line-strong bg-surface-card" : "border-line hover:bg-surface-card"}`}
    >
      <span className="flex items-center justify-between gap-md text-label-sm font-normal">
        <span className="figure text-on-surface-subtle">{position}</span>
        <Outcome status={status} />
      </span>
      <span className="font-medium break-words">{operationTitle(operation)}</span>
      <span className="text-caption text-on-surface-subtle">
        {kindLabel({ kind, is_revision: preview.is_revision ?? false })} · {preview.table_title}
      </span>
    </button>
  );
}

function WhatWasDecided({ operation }: { operation: Operation }) {
  const { status, decided_by, decided_at, feedback } = operation;
  return (
    <div className="flex flex-col gap-sm text-body-sm">
      <p className="flex flex-wrap items-center gap-md">
        <Outcome status={status} />
        {decided_by && decided_at && (
          <span className="text-on-surface-subtle">
            {decided_by} · {formatTime(decided_at)}
          </span>
        )}
      </p>
      {feedback && <Quote>{feedback}</Quote>}
      {status === "failed" && (
        <p className="text-critical-text">
          It couldn&apos;t be carried out: the data had changed since. Fumbo was told, and may ask
          again.
        </p>
      )}
    </div>
  );
}

type DecideProps = { isBusy: boolean; onDecide: (decision: Decision) => Promise<void> };

function Decide({ isBusy, onDecide }: DecideProps) {
  const [isTelling, setIsTelling] = useState(false);
  const [message, setMessage] = useState("");
  const [isMissing, setIsMissing] = useState(false);

  async function sendFeedback(event: FormEvent): Promise<void> {
    event.preventDefault();
    const words = message.trim();
    setIsMissing(!words);
    if (words) await onDecide({ decision: "feedback", message: words });
  }

  return (
    <div className="flex flex-col gap-lg">
      {isTelling && (
        <form
          noValidate
          onSubmit={sendFeedback}
          className="flex animate-surface-enter flex-col gap-md"
        >
          <TextArea
            label="Tell Fumbo what to do instead. It will rethink this change and may ask again."
            rows={3}
            autoFocus
            placeholder="For example: only correct the US dollar rate. The others look like a typing error."
            value={message}
            error={isMissing ? "Say what to do instead." : undefined}
            onChange={(event) => setMessage(event.target.value)}
          />
          <div className="flex justify-end gap-md">
            <Button variant="ghost" onClick={() => setIsTelling(false)}>
              Never mind
            </Button>
            <Button type="submit" disabled={isBusy}>
              Send feedback
            </Button>
          </div>
        </form>
      )}
      <div className="flex flex-wrap justify-end gap-md">
        {!isTelling && (
          <Button variant="ghost" onClick={() => setIsTelling(true)}>
            Give feedback
          </Button>
        )}
        <Button disabled={isBusy} onClick={() => onDecide({ decision: "reject" })}>
          Reject
        </Button>
        <Button
          variant="primary"
          icon="check"
          disabled={isBusy}
          onClick={() => onDecide({ decision: "approve" })}
        >
          Approve change
        </Button>
      </div>
    </div>
  );
}
