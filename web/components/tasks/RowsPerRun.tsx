import Link from "next/link";
import type { ListedRun } from "@/lib/types/runs";
import { countOf, formatNumber, formatWhen } from "@/lib/utils/format";

const MIN_HEIGHT_PERCENT = 1.5; // a run that added nothing is still there

/** A bar for each of a task's runs, oldest first, as tall as the rows it added. */
export function RowsPerRun({ runs }: { runs: ListedRun[] }) {
  const inOrder = [...runs].reverse();
  const most = Math.max(...runs.map((run) => run.changes.inserted), 1);
  const words = inOrder.map((run) => `#${run.number}: ${formatNumber(run.changes.inserted)}`);
  return (
    <div
      role="img"
      aria-label={`Rows added per run. ${words.join(", ")}`}
      className="flex h-[140px] items-end gap-xs border-b border-baseline"
    >
      {inOrder.map((run, index) => (
        <Link
          key={run.id}
          href={`/runs/${run.id}`}
          title={`#${run.number} · ${run.started_at ? formatWhen(run.started_at) : "not started"} · ${countOf(run.changes.inserted, "row")}`}
          className={`flex h-full max-w-[48px] min-w-0 flex-1 items-end hover:opacity-100 ${index === inOrder.length - 1 ? "" : "opacity-60"}`}
        >
          <span
            className="block w-full origin-bottom animate-chart-grow rounded-t-sm bg-series-1"
            style={{
              height: `${Math.max(MIN_HEIGHT_PERCENT, (run.changes.inserted / most) * 100)}%`,
              animationDelay: `${index * 20}ms`,
            }}
          />
        </Link>
      ))}
    </div>
  );
}
