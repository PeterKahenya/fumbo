import { render, type RenderResult } from "@testing-library/react";
import type { ReactNode } from "react";
import { Toaster } from "@/components/ui/Toaster";
import { AppProviders } from "@/lib/providers/AppProviders";
import type { Role, SignedInUser } from "@/lib/types/auth";
import { makeSignedInUser } from "./fixtures";

/** Render part of a page as the app would for someone who is signed in. */
export function renderAs(who: Role | SignedInUser, ui: ReactNode): RenderResult {
  const user = typeof who === "string" ? makeSignedInUser(who) : who;
  return render(
    // Each test starts with nothing remembered from the last one.
    <AppProviders user={user} cache={new Map()}>
      {ui}
      <Toaster />
    </AppProviders>,
  );
}
