"use client";

import { area as areaOf, line as lineOf, scaleLinear } from "d3";
import { useState, type PointerEvent } from "react";
import { useSize } from "@/lib/hooks/useSize";
import {
  barWidth,
  gridOf,
  spread,
  tickIndexes,
  writeTicks,
  type Plot,
  type Series,
} from "@/lib/utils/charts";
import { ChartTooltip, FIRST_SIZE, GridLines, Legend, roomFor } from "./parts";

type PlotChartProps = { title: string; chart: "line" | "area" | "bar"; plot: Plot };

const MAX_END_LABELS = 4;
const LABEL_HEIGHT = 12;
const TICK_ROOM = 76; // a date such as "18 Dec" with air around it
const TOP = 8;
const BOTTOM = 22;
const BAR_DELAY_MS = 20;
const OTHER_BARS = 0.6;
// With many lines colour alone isn't enough: these pairs look alike to some readers.
const DASHES = [undefined, undefined, undefined, "6 3", "2 3", undefined, "8 3 2 3", "4 4"];

const NAMES = { line: "Line chart", area: "Area chart", bar: "Bar chart" };
const lastOf = (values: Series["values"]) => values.findLastIndex((value) => value !== null);

function describe({ title, chart, plot }: PlotChartProps): string {
  const { xs, series, write, axis } = plot;
  const span =
    axis === "names" ? `of ${xs.length} names` : `from ${xs[0]!.label} to ${xs.at(-1)!.label}`;
  const known = series.filter(({ values }) => lastOf(values) >= 0);
  const latest = known.map(({ name, values }) => `${name} ${write(values[lastOf(values)]!)}`);
  return `${title}. ${NAMES[chart]} ${span}. Latest: ${latest.join(", ")}`;
}

/** Lines, areas or upright bars over dates, numbers or names. */
export function PlotChart(props: PlotChartProps) {
  const { chart, plot } = props;
  const { xs, series, write } = plot;
  const [frame, { width, height }] = useSize<HTMLDivElement>(FIRST_SIZE);
  const [pointed, setPointed] = useState<number | null>(null);

  const isBars = chart === "bar";
  const grid = gridOf(
    series.flatMap(({ values }) => values.filter((value) => value !== null)),
    { fromZero: isBars },
  );
  const y = scaleLinear([grid.min, grid.max], [height - BOTTOM, TOP]);
  const left = roomFor(writeTicks(grid.ticks));
  const hasEndLabels = !isBars && series.length <= MAX_END_LABELS;
  const right = width - (hasEndLabels ? roomFor(series.map((one) => write(lastValue(one)))) : 8);
  const slot = (right - left) / xs.length;
  const placed = scaleLinear([xs[0]!.at, xs.at(-1)!.at], [left + 2, right - 2]);
  const x = (index: number) =>
    isBars || xs.length === 1 ? left + slot * (index + 0.5) : placed(xs[index]!.at);
  const dashes = series.map((_, n) => (series.length > MAX_END_LABELS ? DASHES[n] : undefined));

  function point(event: PointerEvent<SVGSVGElement>): void {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left;
    const distances = xs.map((_, index) => Math.abs(x(index) - at));
    setPointed(distances.indexOf(Math.min(...distances)));
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Legend
        mark={isBars ? "square" : "line"}
        items={series.map(({ name, colour }, n) => ({ name, colour, dash: dashes[n] }))}
      />
      <div ref={frame} className="relative min-h-0 flex-1">
        <svg
          role="img"
          aria-label={describe(props)}
          width={width}
          height={height}
          className="absolute inset-0 touch-pan-y"
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => setPointed(null)}
        >
          <GridLines grid={grid} left={left} right={right} y={y} />
          <TimeTicks plot={plot} x={x} y={height - 6} width={right - left} />
          {pointed !== null && !isBars && (
            <line
              x1={x(pointed)}
              x2={x(pointed)}
              y1={TOP}
              y2={height - BOTTOM}
              stroke="var(--color-axis)"
            />
          )}
          {isBars ? (
            <Bars plot={plot} x={x} y={y} slot={slot} pointed={pointed} />
          ) : (
            series.map((one, n) => (
              <Line
                key={one.name}
                series={one}
                x={x}
                y={y}
                base={y(grid.min)}
                isFilled={chart === "area"}
                dash={dashes[n]}
                pointed={pointed}
              />
            ))
          )}
          {hasEndLabels && <EndLabels series={series} write={write} x={right + 6} y={y} />}
        </svg>
        {pointed !== null && (
          <ChartTooltip
            x={x(pointed)}
            y={TOP}
            width={width}
            title={xs[pointed]!.label}
            rows={series
              .filter(({ values }) => values[pointed] !== null)
              .map(({ name, colour, values }) => ({
                name,
                colour,
                value: write(values[pointed]!),
              }))}
          />
        )}
      </div>
    </div>
  );
}

const lastValue = ({ values }: Series): number | null => values[lastOf(values)] ?? null;

type Scale = (value: number) => number;

function TimeTicks({ plot, x, y, width }: { plot: Plot; x: Scale; y: number; width: number }) {
  const { xs } = plot;
  const most = Math.max(2, Math.floor(width / TICK_ROOM));
  const shown = tickIndexes(xs.length, most).filter(
    // days that aren't evenly apart can be too close to name each
    (index, n, all) => !n || index === all.at(-1) || x(index) - x(all[n - 1]!) > TICK_ROOM * 0.6,
  );
  return (
    <g className="figure fill-on-surface-subtle text-axis-tick">
      {shown.map((index) => (
        <text
          key={index}
          x={x(index)}
          y={y}
          textAnchor={
            xs.length < 2
              ? "middle"
              : index === 0
                ? "start"
                : index === xs.length - 1
                  ? "end"
                  : "middle"
          }
        >
          {shortName(xs[index]!.short)}
        </text>
      ))}
    </g>
  );
}

const MAX_TICK_CHARS = 12;
const shortName = (name: string): string =>
  name.length > MAX_TICK_CHARS ? `${name.slice(0, MAX_TICK_CHARS - 1)}…` : name;

type LineProps = {
  series: Series;
  x: Scale;
  y: Scale;
  base: number;
  isFilled: boolean;
  dash: string | undefined;
  pointed: number | null;
};

function Line({ series: { colour, values }, x, y, base, isFilled, dash, pointed }: LineProps) {
  const points = values.flatMap((value, index): [number, number][] =>
    value === null ? [] : [[x(index), y(value)]],
  );
  const shown = points.length === 1 ? 0 : null;
  const value = pointed === null ? null : values[pointed];
  const dot =
    typeof value === "number" ? [x(pointed!), y(value)] : shown === null ? null : points[shown];
  return (
    <g>
      {isFilled && (
        <path
          d={areaOf<[number, number]>().y0(base)(points) ?? ""}
          fill={colour}
          fillOpacity={0.12}
          className="animate-content-enter"
        />
      )}
      <path
        data-series=""
        d={lineOf()(points) ?? ""}
        fill="none"
        stroke={colour}
        strokeWidth={2}
        strokeLinejoin="round"
        strokeLinecap="round"
        // A dashed line can't be drawn by its dashes, so it's simply there.
        {...(dash
          ? { strokeDasharray: dash }
          : { pathLength: 1, strokeDasharray: 1, className: "animate-chart-draw" })}
      />
      {dot && (
        <circle
          cx={dot[0]}
          cy={dot[1]}
          r={4}
          fill={colour}
          stroke="var(--color-surface-card)"
          strokeWidth={2}
        />
      )}
    </g>
  );
}

type EndLabelsProps = {
  series: readonly Series[];
  write: Plot["write"];
  x: number;
  y: Scale & { range: () => number[] };
};

function EndLabels({ series, write, x, y }: EndLabelsProps) {
  const known = series.filter((one) => lastValue(one) !== null);
  const places = spread(
    known.map((one) => y(lastValue(one)!)),
    LABEL_HEIGHT,
    y.range()[0]!,
  );
  return (
    <g className="figure text-axis-tick">
      {known.map((one, index) => (
        <text key={one.name} x={x} y={places[index]} dy="0.32em" className="fill-on-surface-muted">
          {write(lastValue(one))}
        </text>
      ))}
    </g>
  );
}

type BarsProps = { plot: Plot; x: Scale; y: Scale; slot: number; pointed: number | null };

function Bars({ plot: { xs, series }, x, y, slot, pointed }: BarsProps) {
  const whole = barWidth(slot, xs.length);
  const each = whole / series.length;
  const opacityOf = (index: number) => (pointed === null || index === pointed ? 1 : OTHER_BARS);
  return series.map(({ name, colour, values }, n) =>
    values.map((value, index) => {
      if (value === null) return null;
      const start = x(index) - whole / 2 + n * each;
      return (
        <path
          key={`${name} ${xs[index]!.key}`}
          data-bar=""
          d={barPath(start, Math.max(1, each - (series.length > 1 ? 1 : 0)), y(0), y(value))}
          fill={colour}
          fillOpacity={opacityOf(index)}
          className={`animate-chart-grow [transform-box:fill-box] ${value < 0 ? "origin-top" : "origin-bottom"}`}
          style={{ animationDelay: `${Math.min(index, 30) * BAR_DELAY_MS}ms` }}
        />
      );
    }),
  );
}

/** Draw a bar with a flat base and its two far corners rounded by 2 px. */
function barPath(x: number, width: number, base: number, end: number): string {
  const radius = Math.min(2, width / 2, Math.abs(base - end));
  const turn = end < base ? radius : -radius;
  return `M${x},${base}V${end + turn}q0,${-turn},${radius},${-turn}H${x + width - radius}q${radius},0,${radius},${turn}V${base}z`;
}
