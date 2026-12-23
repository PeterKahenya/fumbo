"use client";

import { Outcome, Quote } from "@/components/approvals/Outcome";
import { Card } from "@/components/ui/Card";
import { useDecisions } from "@/lib/hooks/useApprovals";
import type { RunEvent } from "@/lib/types/runs";
import { kindLabel, operationTitle } from "@/lib/utils/approval-words";
import { formatTime } from "@/lib/utils/format";

/** Every change of a run that a person was asked about, and what they said. */
export function Decisions({ events }: { events: RunEvent[] }) {
  const asked = events
    .filter(({ type }) => type === "approval")
    .map(({ payload }) => String(payload.approval_id));
  const { data: approvals } = useDecisions([...new Set(asked)]);
  const operations = approvals?.flatMap((approval) => approval.operations);
  if (!operations?.length) return null;
  return (
    <Card isFlush title="Decisions in this run">
      <ul>
        {operations.map((operation) => {
          const { id, status, preview, feedback, error, decided_by, decided_at } = operation;
          const change = { kind: operation.kind, is_revision: preview.is_revision ?? false };
          return (
            <li key={id} className="flex gap-lg border-t border-line px-[14px] py-lg">
              <div className="flex min-w-0 flex-1 flex-col gap-xs">
                <p>{operationTitle(operation)}</p>
                <p className="text-caption text-on-surface-subtle">
                  {kindLabel(change)} · {preview.table_title}
                </p>
                {feedback && <Quote>{feedback}</Quote>}
                {status === "failed" && error && (
                  <p className="text-critical-text">
                    It was approved, but couldn&apos;t be carried out.
                  </p>
                )}
              </div>
              <div className="shrink-0 text-right text-caption">
                <Outcome status={status} />
                {decided_by && decided_at && (
                  <p className="text-on-surface-subtle">
                    {decided_by} · {formatTime(decided_at)}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
