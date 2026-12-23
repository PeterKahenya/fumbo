"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { StatusChip } from "@/components/runs/RunStatus";
import { RunsTable } from "@/components/runs/RunsTable";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Switch } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Empty, Loaded, Problem } from "@/components/ui/states";
import { changeTask, deleteTask, runTask } from "@/lib/api/tasks";
import { useAction } from "@/lib/hooks/useAction";
import { useTaskTables } from "@/lib/hooks/useCatalogue";
import { useTaskRuns } from "@/lib/hooks/useRuns";
import { useTask } from "@/lib/hooks/useTasks";
import { showToast } from "@/lib/stores/ui-store";
import type { RunList } from "@/lib/types/runs";
import type { Task } from "@/lib/types/tasks";
import { rowsInWords } from "@/lib/utils/catalogue-words";
import { countOf, formatDate, formatDateTime } from "@/lib/utils/format";
import { isActive } from "@/lib/utils/run-words";
import { toTaskChange, valuesOf } from "@/lib/utils/task-values";
import { sourceName, triggerWords } from "@/lib/utils/task-words";
import { RowsPerRun } from "./RowsPerRun";
import { TaskForm } from "./TaskForm";
import { SOURCE_ICONS } from "./TasksScreen";

const TASKS = { label: "Tasks", href: "/tasks" };

export function TaskScreen({ id }: { id: string }) {
  const { data: task, error, mutate } = useTask(id);
  const [isEditing, setIsEditing] = useState(false);
  const keep = (now: Task) => mutate(now, { revalidate: false });

  if (!task) {
    return (
      <Page crumbs={[TASKS, { label: "Task" }]} title="Task">
        <Loaded data={task} error={error} onRetry={mutate}>
          {() => null}
        </Loaded>
      </Page>
    );
  }
  if (!isEditing) {
    return <TaskPage task={task} onEdit={() => setIsEditing(true)} onChanged={keep} />;
  }
  return (
    <Page
      crumbs={[TASKS, { label: task.name }]}
      title="Edit task"
      subtitle="What you change applies from the next run."
    >
      <TaskForm
        initial={valuesOf(task)}
        submitLabel="Save changes"
        onCancel={() => setIsEditing(false)}
        onSubmit={async (values) => {
          await keep(await changeTask(id, toTaskChange(values, task)));
          setIsEditing(false);
          showToast("Task saved.");
        }}
      />
    </Page>
  );
}

type TaskPageProps = {
  task: Task;
  onEdit: () => void;
  onChanged: (task: Task) => Promise<unknown>;
};

function TaskPage({ task, onEdit, onChanged }: TaskPageProps) {
  const router = useRouter();
  const { data: runs, error, mutate } = useTaskRuns(task.id);
  const [isDeleting, setIsDeleting] = useState(false);
  const start = useAction(async () => {
    const run = await runTask(task.id);
    router.push(`/runs/${run.id}`);
  });
  const enable = useAction(async (isOn: boolean) =>
    onChanged(await changeTask(task.id, { is_enabled: isOn })),
  );
  const latest = runs?.runs[0];
  const by = task.created_by ? ` by ${task.created_by}` : "";

  return (
    <Page
      crumbs={[TASKS, { label: task.name }]}
      eyebrow={`Task · created ${formatDate(task.created_at)}${by}`}
      title={task.name}
      chip={latest && <StatusChip run={latest} />}
      subtitle={task.description}
      actions={
        <>
          <Button icon="delete" onClick={() => setIsDeleting(true)}>
            Delete
          </Button>
          <Button icon="edit" onClick={onEdit}>
            Edit
          </Button>
          {task.trigger !== "file_arrival" && (
            <Button variant="primary" icon="play" disabled={start.isBusy} onClick={start.run}>
              Run now
            </Button>
          )}
        </>
      }
    >
      <Problem error={start.problem ?? enable.problem} />
      <div className="grid grid-cols-1 gap-gutter lg:grid-cols-3">
        <Card title="Source">
          <p className="flex gap-md">
            <Icon name={SOURCE_ICONS[task.source]} className="mt-xs text-on-surface-subtle" />
            <SourceLink task={task} />
          </p>
        </Card>
        <Card title="When it runs">
          <p>{triggerWords(task)}</p>
          <p className="text-on-surface-subtle">{nextWords(task)}</p>
          {task.trigger !== "one_off" && (
            <div className="mt-md border-t border-line">
              <Switch
                label={
                  task.trigger === "recurring" ? "Runs on its schedule" : "Runs when files arrive"
                }
                isOn={task.is_enabled}
                onChange={enable.run}
              />
            </div>
          )}
        </Card>
        <Card title="Instructions for Fumbo">
          <p className="break-words whitespace-pre-wrap text-on-surface-muted">
            {task.special_instructions || "None. Fumbo works out the structure of the data itself."}
          </p>
        </Card>
      </div>
      <TablesFilled taskId={task.id} />
      <Loaded data={runs} error={error} onRetry={mutate}>
        {(list) => <TaskRuns list={list} />}
      </Loaded>
      {isDeleting && (
        <ConfirmDialog
          title="Delete this task?"
          confirmLabel="Delete task"
          dismissLabel="Keep task"
          onClose={() => setIsDeleting(false)}
          onConfirm={async () => {
            await deleteTask(task.id);
            showToast("Task deleted.");
            router.push("/tasks");
          }}
        >
          <DeleteWords task={task} runs={runs} />
        </ConfirmDialog>
      )}
    </Page>
  );
}

function TablesFilled({ taskId }: { taskId: string }) {
  const { data: tables } = useTaskTables(taskId);
  if (!tables?.length) return null;
  return (
    <Card title="Tables it fills">
      <ul className="flex flex-wrap gap-x-xl gap-y-sm">
        {tables.map((table) => (
          <li key={table.id} className="flex items-center gap-sm">
            <Icon name="table" size={13} className="text-on-surface-subtle" />
            <Link href={`/visualize/${table.id}`} className="hover:underline">
              {table.title}
            </Link>
            <span className="text-caption text-on-surface-subtle">{rowsInWords(table)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const totalOf = (runs: RunList): number =>
  Object.values(runs.counts).reduce((total, count) => total + count, 0);

function SourceLink({ task }: { task: Task }) {
  const name = sourceName(task);
  if (!task.source_url) return <span className="min-w-0 break-words">{name}</span>;
  return (
    <a
      href={task.source_url}
      target="_blank"
      rel="noreferrer"
      className="min-w-0 break-all hover:underline"
    >
      {name}
    </a>
  );
}

function nextWords(task: Task): ReactNode {
  if (!task.is_enabled) return "Paused";
  if (task.next_run_at) return `Next: ${formatDateTime(task.next_run_at)}`;
  return task.trigger === "file_arrival" ? "Each new file that matches starts a run." : "";
}

function TaskRuns({ list }: { list: RunList }) {
  if (!list.runs.length) {
    return <Empty title="No runs yet">Runs appear here when the task starts.</Empty>;
  }
  return (
    <div className="grid grid-cols-1 items-start gap-gutter xl:grid-cols-[1fr_1.6fr]">
      <Card title="Rows added per run" subtitle={`The last ${countOf(list.runs.length, "run")}`}>
        <RowsPerRun runs={list.runs} />
      </Card>
      <Card
        isFlush
        title="Runs"
        actions={
          <Link
            href="/runs"
            className="text-caption text-on-surface-muted hover:text-on-surface hover:underline"
          >
            All {countOf(totalOf(list), "run")}
          </Link>
        }
      >
        <RunsTable runs={list.runs} />
      </Card>
    </div>
  );
}

function DeleteWords({ task, runs }: { task: Task; runs: RunList | undefined }) {
  const count = runs && totalOf(runs);
  const kept = count ? `Its ${countOf(count, "run")}, their logs` : "Its runs, their logs";
  const waiting = runs?.counts.queued ?? 0;
  const latest = [...(runs?.runs ?? []), ...(task.latest_run ? [task.latest_run] : [])];
  const current = latest.find(({ status }) => isActive(status) && status !== "queued");
  return (
    <>
      <p>
        {task.name} will stop running. {kept}, and all the data it stored stay exactly as they are.
      </p>
      {waiting > 0 && (
        <p>
          {waiting === 1
            ? "The run that is waiting to start is cancelled."
            : `The ${waiting} runs that are waiting to start are cancelled.`}
        </p>
      )}
      {current && <p>The run in progress (#{current.number}) finishes first.</p>}
    </>
  );
}
