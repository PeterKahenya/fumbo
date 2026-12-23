"use client";

import Link from "next/link";
import { RunStatus } from "@/components/runs/RunStatus";
import { Page } from "@/components/shell/Page";
import { ButtonLink } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Empty, Loaded } from "@/components/ui/states";
import { useTasks } from "@/lib/hooks/useTasks";
import type { TaskSource, TaskSummary } from "@/lib/types/tasks";
import { countOf, formatDateTime } from "@/lib/utils/format";
import { sourceName, triggerWords } from "@/lib/utils/task-words";
import { UnhandledFiles } from "./UnhandledFiles";

export const SOURCE_ICONS: Record<TaskSource, IconName> = {
  web_page: "web-page",
  file: "file",
  watched: "folder",
};

export function TasksScreen() {
  const { data, error, mutate } = useTasks();
  return (
    <Page
      crumbs={[{ label: "Tasks" }]}
      title="Tasks"
      subtitle="What Fumbo reads, and when. Each task has one source and one trigger."
      actions={
        <ButtonLink href="/tasks/new" variant="primary" icon="plus">
          New task
        </ButtonLink>
      }
    >
      <UnhandledFiles />
      <Loaded data={data} error={error} onRetry={mutate}>
        {(tasks) =>
          tasks.length ? (
            <Card isFlush>
              <div className="overflow-x-auto">
                <table className="data-table min-w-[980px]">
                  <thead>
                    <tr>
                      <th scope="col">Task</th>
                      <th scope="col">Source</th>
                      <th scope="col">When it runs</th>
                      <th scope="col">Next run</th>
                      <th scope="col">Last run</th>
                      <th scope="col">Feeds</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tasks.map((task) => (
                      <TaskRow key={task.id} task={task} />
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ) : (
            <Empty title="No tasks yet">
              Create a task to tell Fumbo what to read and when. The tables it fills appear in Data
              tables.
            </Empty>
          )
        }
      </Loaded>
    </Page>
  );
}

function TaskRow({ task }: { task: TaskSummary }) {
  return (
    <tr>
      <th scope="row">
        <Link href={`/tasks/${task.id}`} className="font-medium hover:underline">
          {task.name}
        </Link>
      </th>
      <td className="max-w-[260px] text-on-surface-muted">
        <span className="flex items-center gap-md">
          <Icon name={SOURCE_ICONS[task.source]} className="text-on-surface-subtle" />
          <span className="truncate" title={sourceName(task)}>
            {sourceName(task)}
          </span>
        </span>
      </td>
      <td className="text-on-surface-muted">{triggerWords(task)}</td>
      <td className="text-on-surface-muted">
        {!task.is_enabled ? "Paused" : task.next_run_at ? formatDateTime(task.next_run_at) : "—"}
      </td>
      <td>
        {task.latest_run ? (
          <Link href={`/runs/${task.latest_run.id}`} className="hover:underline">
            <RunStatus status={task.latest_run.status} />
          </Link>
        ) : (
          <span className="text-on-surface-subtle">Never run</span>
        )}
      </td>
      <td className="text-on-surface-muted">
        {task.table_count ? countOf(task.table_count, "table") : "Nothing yet"}
      </td>
    </tr>
  );
}
