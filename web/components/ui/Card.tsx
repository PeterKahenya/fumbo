import type { ReactNode } from "react";

type CardProps = {
  title?: ReactNode;
  subtitle?: ReactNode;
  /** Small ghost buttons at the top right. */
  actions?: ReactNode;
  /** Whether what's inside reaches the edges, as a table does. */
  isFlush?: boolean;
  className?: string;
  children: ReactNode;
};

/** A box that holds one thing: a chart, a table, a list. */
export function Card({ title, subtitle, actions, isFlush, className = "", children }: CardProps) {
  return (
    <section
      className={`min-w-0 overflow-hidden rounded-md border border-line bg-surface-card text-body-sm ${isFlush ? "" : "p-card-padding"} ${className}`}
    >
      {(title || actions) && (
        <header
          className={`flex items-start justify-between gap-lg ${isFlush ? "px-card-padding py-lg" : "pb-lg"}`}
        >
          <div className="min-w-0">
            <h2 className="text-title-sm">{title}</h2>
            {subtitle && <p className="text-caption text-on-surface-subtle">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-xs">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}
