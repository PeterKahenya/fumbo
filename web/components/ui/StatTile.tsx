import type { ReactNode } from "react";

type StatTileProps = {
  label: string;
  value: ReactNode;
  /** A line of context below the figure. */
  note?: ReactNode;
  /** Whether the figure stands for something that needs attention. */
  isWarning?: boolean;
};

/** One figure with its name. */
export function StatTile({ label, value, note, isWarning }: StatTileProps) {
  return (
    <div
      role="group"
      aria-label={label}
      className="min-w-0 rounded-md border border-line bg-surface-card p-[14px]"
    >
      <p className="truncate text-caption text-on-surface-subtle">{label}</p>
      <p className={`figure truncate text-figure-lg ${isWarning ? "text-warning" : ""}`}>{value}</p>
      {note && <p className="truncate text-label-sm font-normal text-on-surface-subtle">{note}</p>}
    </div>
  );
}
