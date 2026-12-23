"use client";

import useSWR from "swr";
import { getSettings } from "@/lib/api/settings";

export const useSettings = () => useSWR("/settings", getSettings);
