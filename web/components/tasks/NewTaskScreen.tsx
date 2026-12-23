"use client";

import { useRouter } from "next/navigation";
import { Page } from "@/components/shell/Page";
import { createTask } from "@/lib/api/tasks";
import { showToast } from "@/lib/stores/ui-store";
import { emptyTask, toNewTask, type TaskValues } from "@/lib/utils/task-values";
import { TaskForm } from "./TaskForm";

/** @param pattern The files to start from, for a file that matched no task. */
export function NewTaskScreen({ pattern }: { pattern?: string }) {
  const router = useRouter();
  const initial: TaskValues = pattern
    ? { ...emptyTask, source: "watched", trigger: "file_arrival", pattern }
    : emptyTask;
  return (
    <Page
      crumbs={[{ label: "Tasks", href: "/tasks" }, { label: "New task" }]}
      title="New task"
      subtitle="Tell Fumbo what to read and when. It works out the structure of the data itself."
    >
      <TaskForm
        initial={initial}
        submitLabel="Create task"
        onCancel={() => router.push("/tasks")}
        onSubmit={async (values) => {
          const task = await createTask(toNewTask(values));
          showToast("Task created.");
          router.push(`/tasks/${task.id}`);
        }}
      />
    </Page>
  );
}
