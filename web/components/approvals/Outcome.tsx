import type { ChangeSummary, OperationStatus } from "@/lib/types/approvals";
import { kindLabel, OUTCOME_NAMES } from "@/lib/utils/approval-words";

const MARKS: Record<OperationStatus, string> = {
  proposed: "size-[7px] rounded-sm bg-warning",
  approved: "size-[7px] rounded-sm bg-good",
  applied: "size-[7px] rounded-sm bg-good",
  failed: "size-[7px] rounded-sm bg-good",
  rejected: "",
  timed_out: "size-[7px] rounded-sm border-[1.5px] border-serious",
  cancelled: "h-px w-[7px] bg-on-surface-subtle",
};

/** A mark and a word for what became of a change. */
export function Outcome({ status }: { status: OperationStatus }) {
  return (
    <span className="inline-flex items-center gap-[7px] whitespace-nowrap text-on-surface-muted">
      {status === "rejected" ? (
        <span aria-hidden="true" className="text-[10px] leading-none text-on-surface-muted">
          ✕
        </span>
      ) : (
        <span aria-hidden="true" className={`shrink-0 ${MARKS[status]}`} />
      )}
      {OUTCOME_NAMES[status]}
    </span>
  );
}

/** What kind of change it is, in a small box. */
export function KindLabel({ change }: { change: Pick<ChangeSummary, "kind" | "is_revision"> }) {
  return (
    <span className="inline-flex shrink-0 rounded-sm border border-line bg-surface-inset px-sm py-xxs text-label-sm whitespace-nowrap text-on-surface-muted">
      {kindLabel(change)}
    </span>
  );
}

/** What someone said about a change, in their words. */
export function Quote({ children }: { children: string }) {
  return <p className="break-words text-on-surface-muted">“{children}”</p>;
}
