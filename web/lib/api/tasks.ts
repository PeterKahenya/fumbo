import { run, type Run } from "@/lib/types/runs";
import {
  task,
  taskList,
  type NewTask,
  type Task,
  type TaskChange,
  type TaskSummary,
} from "@/lib/types/tasks";
import { request, send } from "./client";

export const getTasks = async (): Promise<TaskSummary[]> =>
  (await request(taskList, { url: "/tasks" })).tasks;

export const getTask = (id: string): Promise<Task> => request(task, { url: `/tasks/${id}` });

export const createTask = (values: NewTask): Promise<Task> =>
  request(task, { method: "post", url: "/tasks", data: values });

export const changeTask = (id: string, change: TaskChange): Promise<Task> =>
  request(task, { method: "patch", url: `/tasks/${id}`, data: change });

export const deleteTask = (id: string): Promise<void> =>
  send({ method: "delete", url: `/tasks/${id}` });

/** Queue a run now, besides those the task's schedule starts. */
export const runTask = (id: string): Promise<Run> =>
  request(run, { method: "post", url: `/tasks/${id}/runs` });
