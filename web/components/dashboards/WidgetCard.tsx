"use client";

import { useMemo, useState, type ReactNode } from "react";
import { Rows } from "@/components/catalogue/RowsTable";
import { Chart } from "@/components/charts/Chart";
import { ResultTable } from "@/components/charts/ResultTable";
import { Sparkline } from "@/components/charts/Sparkline";
import { Button, IconButton } from "@/components/ui/Button";
import { Problem } from "@/components/ui/states";
import { widgetSpec, type QueryResult, type StatSpec, type WidgetSpec } from "@/lib/types/widgets";
import { statOf } from "@/lib/utils/charts";

type WidgetCardProps = {
  title: string;
  /** What to draw. It's checked here, since the page can't trust it. */
  spec: unknown;
  data: QueryResult | undefined;
  error: Error | undefined;
  onRetry: () => void;
  /** Something before the title, such as a handle to move it by. */
  handle?: ReactNode;
  /** Something after it, such as where it came from or how to take it away. */
  extras?: ReactNode;
  /** Whether it can be moved about now. */
  isEditing?: boolean;
};

/** Whether what a widget shows is the answer to a query, to be read with it. */
export function needsData(spec: unknown): boolean {
  const { data } = widgetSpec.safeParse(spec);
  return data?.kind === "chart" || data?.kind === "stat" || data?.kind === "table";
}

/** A chart, table, figure or note on its card. It fills the place it's given. */
export function WidgetCard(props: WidgetCardProps) {
  const { title, spec, data, handle, extras, isEditing } = props;
  const checked = useMemo(() => widgetSpec.safeParse(spec).data, [spec]);
  const [isTable, setIsTable] = useState(false);
  const isStat = checked?.kind === "stat";
  const isFlush = checked?.kind === "table" || checked?.kind === "raw_rows";
  return (
    <section
      {...(isStat ? { role: "group", "aria-label": title } : {})}
      className={`flex h-full min-w-0 flex-col overflow-hidden rounded-md border bg-surface-card text-body-sm ${isEditing ? "border-dashed border-axis" : "border-line"} ${isStat ? "p-[14px]" : isFlush ? "" : "p-card-padding"}`}
    >
      <header
        className={`flex items-start gap-md ${isFlush ? "px-card-padding pt-card-padding" : ""} ${isStat ? "" : "pb-lg"}`}
      >
        {handle}
        {isStat ? (
          <p className="min-w-0 flex-1 truncate text-caption text-on-surface-subtle">{title}</p>
        ) : (
          <h2 className="min-w-0 flex-1 truncate text-title-sm" title={title}>
            {title}
          </h2>
        )}
        <span className="-my-xs flex shrink-0 items-center gap-xs">
          {checked?.kind === "chart" && data && (
            <IconButton
              icon={isTable ? "runs" : "table"}
              label={isTable ? "Show as a chart" : "Show as a table"}
              onClick={() => setIsTable((now) => !now)}
            />
          )}
          {extras}
        </span>
      </header>
      {checked ? (
        <Body {...props} spec={checked} isTable={isTable} />
      ) : (
        <p className="text-on-surface-subtle">
          This can&apos;t be shown. Remove it, or add it again.
        </p>
      )}
    </section>
  );
}

type BodyProps = Omit<WidgetCardProps, "spec"> & { spec: WidgetSpec; isTable: boolean };

function Body({ title, spec, data, error, onRetry, isTable }: BodyProps) {
  if (spec.kind === "text") {
    return <p className="overflow-y-auto break-words whitespace-pre-wrap">{spec.text}</p>;
  }
  if (spec.kind === "raw_rows") {
    return (
      <div className="flex min-h-0 flex-1 flex-col border-t border-line">
        <Rows tableId={spec.table_id} title={title} />
      </div>
    );
  }
  if (!data) {
    return error ? (
      <div className={`flex flex-col items-start gap-md ${spec.kind === "table" ? "p-xl" : ""}`}>
        <Problem error={error} />
        <Button size="small" icon="re-run" onClick={() => onRetry()}>
          Try again
        </Button>
      </div>
    ) : (
      <div role="status" aria-label="Loading" className="min-h-[24px] flex-1 rounded-sm skeleton" />
    );
  }
  if (spec.kind === "stat") return <Stat spec={spec} data={data} />;
  if (spec.kind === "table") return <ResultTable title={title} result={data} />;
  return <Chart title={title} spec={spec} result={data} isTable={isTable} />;
}

function Stat({ spec, data }: { spec: StatSpec; data: QueryResult }) {
  const { value, change, at, history } = statOf(spec, data);
  const isUp = change?.startsWith("+");
  const isDown = change?.startsWith("−");
  return (
    <>
      <p className="flex min-w-0 flex-wrap items-baseline gap-x-md">
        <span className="figure truncate text-figure-lg" title={value}>
          {value}
        </span>
        {change && (
          <span
            role="img"
            aria-label={isUp || isDown ? `${isUp ? "up" : "down"} ${change.slice(1)}` : "no change"}
            className={`figure text-caption ${isUp ? "text-up" : isDown ? "text-down" : "text-on-surface-subtle"}`}
          >
            {`${isUp ? "↗ " : isDown ? "↘ " : ""}${change}`}
          </span>
        )}
      </p>
      <div className="min-h-0 flex-1 py-xs">
        <Sparkline values={history} className="h-full max-h-[32px]" />
      </div>
      <p className="truncate text-label-sm font-normal text-on-surface-subtle">
        {[spec.context, at].filter(Boolean).join(" · ")}
      </p>
    </>
  );
}
