/** What the task form holds, and how it goes to and from the service. */

import type { NewTask, Task, TaskChange, TaskSource, TriggerKind } from "@/lib/types/tasks";
import { problemsIn } from "./forms";
import { fromCron, toCron, type Schedule } from "./schedule";

export type TaskValues = Schedule & {
  name: string;
  description: string;
  source: TaskSource;
  url: string;
  pattern: string;
  /** A file that was just uploaded. */
  upload: { id: string; name: string } | null;
  /** The name of the file a stored task already reads. */
  keptFile: string | null;
  trigger: TriggerKind;
  /** A stored schedule that the form can't show. It stays until another is chosen. */
  keptCron: string | null;
  instructions: string;
};

export const TIME_ZONE = "Africa/Nairobi";

export const emptyTask: TaskValues = {
  name: "",
  description: "",
  source: "web_page",
  url: "",
  pattern: "",
  upload: null,
  keptFile: null,
  trigger: "recurring",
  repeat: "weekly",
  time: "15:30",
  days: [5],
  dayOfMonth: 1,
  keptCron: null,
  instructions: "",
};

/** Fill the form in with a stored task. */
export function valuesOf(task: Task): TaskValues {
  const schedule = task.cron ? fromCron(task.cron) : null;
  return {
    ...emptyTask,
    ...schedule,
    ...(schedule?.repeat === "weekly" ? {} : { days: emptyTask.days }),
    name: task.name,
    description: task.description,
    source: task.source,
    url: task.source_url ?? "",
    pattern: task.watch_pattern ?? "",
    keptFile: task.upload?.name ?? task.source_path,
    trigger: task.trigger,
    keptCron: task.cron && !schedule ? task.cron : null,
    instructions: task.special_instructions,
  };
}

/** Say what is missing, by the service's name for each field. */
export function problemsOf(values: TaskValues): Readonly<Record<string, string>> {
  const { source, trigger } = values;
  const needsDays =
    trigger === "recurring" &&
    !values.keptCron &&
    values.repeat === "weekly" &&
    !values.days.length;
  return (
    problemsIn({
      name: !values.name.trim() && "Give the task a name.",
      source_url: source === "web_page" && !values.url.trim() && "Give the page's web address.",
      upload_id: source === "file" && !values.upload && !values.keptFile && "Choose a file.",
      watch_pattern:
        source === "watched" && !values.pattern.trim() && "Say which files this task handles.",
      cron: needsDays && "Choose at least one day.",
    }) ?? {}
  );
}

/** Write the form as a new task, with only what belongs to its source and trigger. */
export function toNewTask(values: TaskValues, timezone: string = TIME_ZONE): NewTask {
  const { source, trigger } = values;
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    source,
    ...(source === "web_page" && { source_url: values.url.trim() }),
    ...(source === "watched" && { watch_pattern: values.pattern.trim() }),
    ...(source === "file" && values.upload && { upload_id: values.upload.id }),
    trigger,
    ...(trigger === "recurring" && { cron: values.keptCron ?? toCron(values), timezone }),
    special_instructions: values.instructions.trim(),
  };
}

/** Write the form as a change to a stored task. A file that wasn't replaced isn't named. */
export function toTaskChange(values: TaskValues, task: Task): TaskChange {
  return toNewTask(values, task.cron ? task.timezone : TIME_ZONE);
}
