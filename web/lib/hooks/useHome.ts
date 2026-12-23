"use client";

import useSWR from "swr";
import { getHome, search } from "@/lib/api/home";
import type { Home } from "@/lib/types/home";

const REFRESH_MS = 60_000;
const LIVE_REFRESH_MS = 10_000; // while a run is going

export const useHome = () =>
  useSWR("/home", () => getHome(), {
    refreshInterval: (home?: Home) =>
      home?.admin?.active_runs.length ? LIVE_REFRESH_MS : REFRESH_MS,
  });

/** What matches a few words, or nothing for as long as there are none. */
export const useSearch = (words: string) =>
  useSWR(words && ["/search", words], () => search(words), { keepPreviousData: true });
