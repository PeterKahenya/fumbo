import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api/client";
import { Button } from "./Button";

/** What went wrong with what someone just tried, or nothing. */
export function Problem({ error }: { error: Pick<ApiError, "message"> | null | undefined }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-body-sm text-critical-text">
      {error.message}
    </p>
  );
}

/** Shimmering bars in place of something that is on its way. */
export function Loading({ label = "Loading", rows = 4 }: { label?: string; rows?: number }) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-md">
      {Array.from({ length: rows }, (_, row) => (
        <span key={row} className="h-row-height rounded-md bg-surface-card skeleton" />
      ))}
    </div>
  );
}

type EmptyProps = { title: string; children?: ReactNode; action?: ReactNode };

/** What belongs in an empty place, and how to get it there. */
export function Empty({ title, children, action }: EmptyProps) {
  return (
    <div className="flex flex-col items-center gap-sm rounded-md border border-dashed border-line px-xl py-3xl text-center">
      <p className="font-medium">{title}</p>
      {children && (
        <div className="max-w-[460px] text-body-sm text-on-surface-subtle">{children}</div>
      )}
      {action && <div className="mt-md">{action}</div>}
    </div>
  );
}

type LoadedProps<T> = {
  data: T | undefined;
  error: Error | undefined;
  onRetry: () => void;
  loading?: ReactNode;
  children: (data: T) => ReactNode;
};

/** Something read from the service: on its way, refused, or here. What is here stays on screen. */
export function Loaded<T>({ data, error, onRetry, loading, children }: LoadedProps<T>) {
  if (data !== undefined) return children(data);
  if (!error) return loading ?? <Loading />;
  return (
    <div className="flex flex-col items-start gap-lg rounded-md border border-line bg-surface-card p-xl">
      <Problem error={error} />
      <Button icon="re-run" onClick={() => onRetry()}>
        Try again
      </Button>
    </div>
  );
}
