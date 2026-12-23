"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";
import { SWRConfig, type Cache } from "swr";
import { ApiError } from "@/lib/api/client";
import type { SignedInUser } from "@/lib/types/auth";

const Session = createContext<SignedInUser | null>(null);

type AppProvidersProps = {
  user: SignedInUser;
  /** Where answers are remembered; tests give each its own. */
  cache?: Cache;
  children: ReactNode;
};

/** Say who is signed in, and how answers from the service are kept fresh. */
export function AppProviders({ user, cache, children }: AppProvidersProps) {
  const config = useMemo(
    () => ({
      ...(cache ? { provider: () => cache } : {}),
      // Asking again only helps when no answer came; a refusal stays a refusal.
      shouldRetryOnError: (error: unknown) =>
        cache === undefined && error instanceof ApiError && error.code === "unreachable",
    }),
    [cache],
  );
  return (
    <Session value={user}>
      <SWRConfig value={config}>{children}</SWRConfig>
    </Session>
  );
}

/** Return who is signed in. */
export function useSession(): SignedInUser {
  const user = useContext(Session);
  if (!user) throw new Error("`useSession` only works inside `AppProviders`.");
  return user;
}
