import { Icon } from "@/components/ui/Icon";
import type { RunView } from "@/lib/utils/run-view";

type PlanListProps = {
  plan: RunView["plan"];
  /** Whether the step it's on is really going, and not waiting or stopped. */
  isGoing: boolean;
};

/** Fumbo's plan, ticked off step by step. */
export function PlanList({ plan, isGoing }: PlanListProps) {
  if (!plan.length) {
    return (
      <p className="text-on-surface-subtle">Fumbo makes a plan once it has seen the source.</p>
    );
  }
  return (
    <ol aria-label="Plan" className="flex flex-col">
      {plan.map(({ text, status }, index) => (
        <li
          key={index}
          aria-current={status === "in_progress" ? "step" : undefined}
          className="relative flex gap-lg pb-lg last:pb-0"
        >
          {index < plan.length - 1 && (
            <span
              aria-hidden="true"
              className={`absolute top-[18px] bottom-0 left-[8px] w-px ${status === "completed" ? "bg-accent" : "bg-line"}`}
            />
          )}
          <StepMark status={status} isGoing={isGoing} />
          <span
            className={`min-w-0 break-words ${status === "pending" ? "text-on-surface-subtle" : ""} ${status === "in_progress" ? "font-medium" : ""}`}
          >
            {text}
            {status === "completed" && <span className="sr-only"> (done)</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

function StepMark({
  status,
  isGoing,
}: {
  status: PlanListProps["plan"][number]["status"];
  isGoing: boolean;
}) {
  const box = "mt-xxs grid size-[17px] shrink-0 place-items-center rounded-full";
  if (status === "completed") {
    return (
      <span aria-hidden="true" className={`${box} bg-accent text-on-accent`}>
        <Icon name="check" size={10} />
      </span>
    );
  }
  if (status === "in_progress") {
    return (
      <span aria-hidden="true" className={`${box} border border-accent`}>
        <span
          className={`size-[7px] rounded-full bg-accent ${isGoing ? "animate-live-pulse" : ""}`}
        />
      </span>
    );
  }
  return <span aria-hidden="true" className={`${box} border border-line-strong`} />;
}
