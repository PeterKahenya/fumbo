"use client";

import { useState } from "react";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Choices } from "@/components/ui/fields";
import { Empty, Loaded } from "@/components/ui/states";
import { useRunCounts, useRuns } from "@/lib/hooks/useRuns";
import type { RunList, RunStatus } from "@/lib/types/runs";
import { formatNumber } from "@/lib/utils/format";
import { STATUS_NAMES } from "@/lib/utils/run-words";
import { RunsTable } from "./RunsTable";

const FILTERS: readonly RunStatus[] = [
  "running",
  "awaiting_approval",
  "queued",
  "completed",
  "failed",
  "rolled_back",
  "cancelled",
];

export function RunsScreen() {
  const [filter, setFilter] = useState<RunStatus | "all">("all");
  const { pages, error, mutate, hasMore, showMore, isReading } = useRuns(
    filter === "all" ? [] : [filter],
  );
  const { data: counts } = useRunCounts();
  return (
    <Page
      crumbs={[{ label: "Runs" }]}
      title="Runs"
      subtitle="Every run of every task, newest first. Runs of the same task never overlap: a new one waits for the last to finish."
    >
      <Choices label="Status" options={optionsOf(counts)} value={filter} onChange={setFilter} />
      <Loaded data={pages} error={error} onRetry={mutate}>
        {(read) => {
          const runs = read.flatMap((page) => page.runs);
          if (!runs.length) {
            return filter === "all" ? (
              <Empty title="No runs yet">Runs appear here when a task starts.</Empty>
            ) : (
              <Empty title="No runs with this status" />
            );
          }
          return (
            <>
              <Card isFlush>
                <RunsTable runs={runs} hasTask />
              </Card>
              {hasMore && (
                <Button className="self-center" disabled={isReading} onClick={showMore}>
                  Show older runs
                </Button>
              )}
            </>
          );
        }}
      </Loaded>
      <p className="text-caption text-on-surface-subtle">
        Logs and summaries of every run are kept for review and audit.
      </p>
    </Page>
  );
}

function optionsOf(counts: RunList["counts"] | undefined) {
  const total = Object.values(counts ?? {}).reduce((sum, count) => sum + count, 0);
  const label = (name: string, count: number) => (counts ? `${name} ${formatNumber(count)}` : name);
  return [
    { value: "all" as const, label: label("All", total) },
    ...FILTERS.map((status) => ({
      value: status,
      label: label(STATUS_NAMES[status], counts?.[status] ?? 0),
    })),
  ];
}
