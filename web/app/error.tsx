"use client";

import { Button } from "@/components/ui/Button";

type ErrorPageProps = { error: Error & { digest?: string }; reset: () => void };

/** In place of a page that broke. What went wrong means nothing to the people using it. */
export default function ErrorPage({ reset }: ErrorPageProps) {
  return (
    <main className="flex min-h-dvh flex-1 flex-col items-center justify-center gap-md p-2xl text-center">
      <h1 className="text-headline-lg">This page couldn&apos;t be shown</h1>
      <p className="text-body-sm text-on-surface-subtle">
        Something went wrong. Nothing that is stored has changed.
      </p>
      <Button icon="re-run" onClick={reset}>
        Try again
      </Button>
    </main>
  );
}
