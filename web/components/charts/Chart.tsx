"use client";

import { useMemo } from "react";
import type { ChartSpec, QueryResult } from "@/lib/types/widgets";
import { plotOf } from "@/lib/utils/charts";
import { formatNumber } from "@/lib/utils/format";
import { HeatMap } from "./HeatMap";
import { NameBars } from "./NameBars";
import { PlotChart } from "./PlotChart";
import { ResultTable } from "./ResultTable";
import { ScatterChart } from "./ScatterChart";

type ChartProps = {
  title: string;
  spec: ChartSpec;
  result: QueryResult;
  /** Show the figures behind it instead. */
  isTable?: boolean;
};

/** A chart that fills its place, which gives it a height. */
export function Chart(props: ChartProps) {
  const { title, result, isTable } = props;
  if (!result.rows.length) return <NoFigures />;
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {isTable ? <ResultTable title={title} result={result} /> : <Drawing {...props} />}
      {result.is_cut_short && (
        <Note>Only the first {formatNumber(result.rows.length)} rows are shown.</Note>
      )}
    </div>
  );
}

const NoFigures = () => (
  <p className="grid flex-1 place-items-center p-xl text-center text-on-surface-subtle">
    No figures for this time range.
  </p>
);

const Note = ({ children }: { children: React.ReactNode }) => (
  <p className="pt-sm text-caption text-on-surface-subtle">{children}</p>
);

function Drawing({ title, spec, result }: ChartProps) {
  const hasFigure = result.rows.some((row) =>
    [spec.x, ...spec.y].every((place) => row[place] !== null && row[place] !== ""),
  );
  if (!hasFigure) return <NoFigures />;
  if (spec.chart === "scatter") return <ScatterChart title={title} spec={spec} result={result} />;
  if (spec.chart === "heatmap") return <HeatMap title={title} spec={spec} result={result} />;
  return <Plotted title={title} spec={spec} result={result} chart={spec.chart} />;
}

type PlottedProps = ChartProps & { chart: "line" | "area" | "bar" };

function Plotted({ title, spec, result, chart }: PlottedProps) {
  const plot = useMemo(() => plotOf(spec, result), [spec, result]);
  const isListed = chart === "bar" && plot.axis === "names" && plot.series.length === 1;
  return (
    <>
      {isListed ? (
        <NameBars title={title} plot={plot} />
      ) : (
        <PlotChart title={title} chart={chart} plot={plot} />
      )}
      {plot.leftOut > 0 && (
        <Note>
          {plot.leftOut} more {plot.leftOut === 1 ? "isn't" : "aren't"} drawn. Show it as a table to
          see them all.
        </Note>
      )}
    </>
  );
}
