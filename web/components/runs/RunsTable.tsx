import Link from "next/link";
import type { ListedRun } from "@/lib/types/runs";
import { formatElapsed, formatWhen } from "@/lib/utils/format";
import { changesInWords, tookSeconds, TRIGGER_NAMES } from "@/lib/utils/run-words";
import { RunStatus } from "./RunStatus";

type RunsTableProps = {
  runs: ListedRun[];
  /** Left out on a task's own page, where every run is the same task's. */
  hasTask?: boolean;
};

export function RunsTable({ runs, hasTask = false }: RunsTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className={`data-table ${hasTask ? "min-w-[980px]" : "min-w-[640px]"}`}>
        <thead>
          <tr>
            <th scope="col">Run</th>
            {hasTask && <th scope="col">Task</th>}
            <th scope="col">Status</th>
            <th scope="col">Started</th>
            <th scope="col" className="num">
              Took
            </th>
            <th scope="col">What changed</th>
            {hasTask && <th scope="col">Trigger</th>}
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id}>
              <th scope="row" className="figure">
                <Link href={`/runs/${run.id}`} className="hover:underline">
                  #{run.number}
                </Link>
              </th>
              {hasTask && (
                <td>
                  <Link href={`/runs/${run.id}`} className="font-medium hover:underline">
                    {run.task.name}
                  </Link>
                  {run.task.is_deleted && (
                    <span className="text-on-surface-subtle"> (deleted)</span>
                  )}
                </td>
              )}
              <td>
                <RunStatus status={run.status} isPartlyRolledBack={run.is_partly_rolled_back} />
              </td>
              <td className="text-on-surface-muted">
                {run.started_at ? formatWhen(run.started_at) : "—"}
              </td>
              <td className="num text-on-surface-muted">{took(run)}</td>
              <td className="text-on-surface-muted">
                {run.status === "queued" ? "—" : changesInWords(run.changes)}
              </td>
              {hasTask && <td className="text-on-surface-subtle">{TRIGGER_NAMES[run.trigger]}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function took(run: ListedRun): string {
  const seconds = tookSeconds(run);
  return seconds === null ? "—" : formatElapsed(seconds);
}
