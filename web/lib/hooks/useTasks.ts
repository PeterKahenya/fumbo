"use client";

import useSWR from "swr";
import { getUnhandledFiles } from "@/lib/api/files";
import { getTask, getTasks } from "@/lib/api/tasks";

const REFRESH_MS = 30_000; // runs come and go while the page is open

export const useTasks = () => useSWR("/tasks", getTasks, { refreshInterval: REFRESH_MS });

export const useTask = (id: string) => useSWR(["/tasks", id], () => getTask(id));

export const useUnhandledFiles = () =>
  useSWR("/files/unhandled", getUnhandledFiles, { refreshInterval: REFRESH_MS });
