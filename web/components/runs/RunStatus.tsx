import type { RunStatus as Status, RunSummary } from "@/lib/types/runs";
import { STATUS_NAMES } from "@/lib/utils/run-words";

const MARKS: Record<Status, string> = {
  queued: "size-[7px] rounded-full border border-on-surface-subtle",
  // It pulses three times, about 5 seconds, then stays still.
  running: "size-[7px] rounded-full bg-accent animate-live-pulse [animation-iteration-count:3]",
  awaiting_approval: "size-[7px] rounded-sm bg-warning",
  completed: "size-[7px] rounded-sm bg-good",
  failed: "size-[7px] rounded-sm bg-critical",
  rolled_back: "",
  cancelled: "h-px w-[7px] bg-on-surface-subtle",
};

/** The mark for how a run stands. It always goes with words. */
export function StatusMark({ status }: { status: Status }) {
  if (status === "rolled_back") {
    return (
      <span aria-hidden="true" className="figure text-figure-sm">
        ↺
      </span>
    );
  }
  return <span aria-hidden="true" className={`shrink-0 ${MARKS[status]}`} />;
}

/** A mark and a word for how a run stands. */
export function RunStatus({
  status,
  isPartlyRolledBack = false,
}: {
  status: Status;
  isPartlyRolledBack?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-[7px] whitespace-nowrap ${status === "running" ? "text-on-surface" : "text-on-surface-muted"}`}
    >
      <StatusMark status={status} />
      {STATUS_NAMES[status]}
      {status === "running" && <WorkingDots />}
      {isPartlyRolledBack && (
        <span className="text-on-surface-subtle">
          <span aria-hidden="true">↺ </span>Partly rolled back
        </span>
      )}
    </span>
  );
}

/** Three dots for something that is going. */
export function WorkingDots() {
  return (
    <span aria-hidden="true" className="inline-flex gap-[3px]">
      {[0, 1, 2].map((dot) => (
        <span
          key={dot}
          className="size-[3px] animate-working-dots rounded-full bg-accent [animation-iteration-count:4]"
          style={{ animationDelay: `${dot * 150}ms` }}
        />
      ))}
    </span>
  );
}

/** How a run stands, in a box beside a title. */
export function StatusChip({ run }: { run: Pick<RunSummary, "status" | "is_partly_rolled_back"> }) {
  return (
    <span className="rounded-sm border border-line bg-surface-inset px-[10px] py-[3px] text-body-sm">
      <RunStatus status={run.status} isPartlyRolledBack={run.is_partly_rolled_back} />
    </span>
  );
}
