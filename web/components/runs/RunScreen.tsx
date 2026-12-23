"use client";

import { Page } from "@/components/shell/Page";
import { Loaded } from "@/components/ui/states";
import { useRun } from "@/lib/hooks/useRuns";
import { isActive } from "@/lib/utils/run-words";
import { FinishedRun } from "./FinishedRun";
import { LiveRun } from "./LiveRun";

/** A run: live while it goes, and its summary once it has ended. */
export function RunScreen({ id }: { id: string }) {
  const { data: run, error, mutate } = useRun(id);
  if (!run) {
    return (
      <Page crumbs={[{ label: "Runs", href: "/runs" }, { label: "Run" }]} title="Run">
        <Loaded data={run} error={error} onRetry={mutate}>
          {() => null}
        </Loaded>
      </Page>
    );
  }
  const read = () => void mutate();
  return isActive(run.status) ? (
    <LiveRun
      run={run}
      onChange={read}
      onCancelled={(now) => void mutate(now, { revalidate: false })}
    />
  ) : (
    <FinishedRun run={run} onChange={read} />
  );
}
