"use client";

import useSWR from "swr";
import { getAccess } from "@/lib/api/access";

/** Every active explorer with the tables they were given. */
export const useAccess = () => useSWR("/access", () => getAccess());
