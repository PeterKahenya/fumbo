"use client";

import { useCallback, useState } from "react";
import { ApiError } from "@/lib/api/client";

type Action<Args extends unknown[]> = {
  /** Do it. Resolves to whether it worked; what went wrong is in `problem`. */
  run: (...args: Args) => Promise<boolean>;
  isBusy: boolean;
  problem: ApiError | null;
  clear: () => void;
};

/** Do something for someone, keeping track of whether it's under way and how it was refused. */
export function useAction<Args extends unknown[]>(
  action: (...args: Args) => Promise<unknown>,
): Action<Args> {
  const [isBusy, setIsBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);

  async function run(...args: Args): Promise<boolean> {
    setIsBusy(true);
    setProblem(null);
    try {
      await action(...args);
      return true;
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setProblem(error);
      return false;
    } finally {
      setIsBusy(false);
    }
  }
  return { run, isBusy, problem, clear: useCallback(() => setProblem(null), []) };
}
