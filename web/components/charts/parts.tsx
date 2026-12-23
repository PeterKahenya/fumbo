"use client";

import type { ReactNode } from "react";
import { writeTicks, type Grid } from "@/lib/utils/charts";

/** The size of a chart until its place has been measured. */
export const FIRST_SIZE = { width: 640, height: 280 };
const FIGURE_WIDTH = 6.2; // of Geist Mono at 10 px
const LABEL_GAP = 10;

/** Return how much room words take beside a plot. */
export const roomFor = (words: readonly string[]): number =>
  Math.max(0, ...words.map((word) => word.length)) * FIGURE_WIDTH + LABEL_GAP;

type GridLinesProps = { grid: Grid; left: number; right: number; y: (value: number) => number };

/** A few dashed lines with their figures, over a solid baseline. */
export function GridLines({ grid, left, right, y }: GridLinesProps) {
  const words = writeTicks(grid.ticks);
  return (
    <g className="figure fill-on-surface-subtle text-axis-tick">
      {grid.ticks.map((tick, index) => (
        <g key={tick}>
          <line
            x1={left}
            x2={right}
            y1={y(tick)}
            y2={y(tick)}
            stroke={`var(--color-${tick === grid.min ? "baseline" : "gridline"})`}
            strokeDasharray={tick === grid.min ? undefined : "2 4"}
          />
          <text x={left - 6} y={y(tick)} dy="0.32em" textAnchor="end">
            {words[index]}
          </text>
        </g>
      ))}
    </g>
  );
}

type TooltipProps = {
  /** Where it points, and how much room there is around that. */
  x: number;
  y: number;
  width: number;
  title: ReactNode;
  rows: readonly { name: string; value: string; colour?: string }[];
};

/** What a place on a chart is worth. */
export function ChartTooltip({ x, y, width, title, rows }: TooltipProps) {
  const isRight = x > width / 2;
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute z-20 rounded-md border border-line bg-surface-panel p-[10px] text-caption shadow-tooltip"
      style={{
        left: x,
        top: y,
        transform: `translate(${isRight ? "calc(-100% - 12px)" : "12px"}, 0)`,
      }}
    >
      <p className="mb-xs whitespace-nowrap text-on-surface-subtle">{title}</p>
      {rows.map(({ name, value, colour }) => (
        <p key={name} className="flex items-center gap-sm whitespace-nowrap">
          {colour && (
            <span
              aria-hidden="true"
              className="h-[2px] w-[10px] shrink-0"
              style={{ background: colour }}
            />
          )}
          <span className="max-w-[180px] truncate text-on-surface-muted">{name}</span>
          <span className="figure ml-auto pl-lg">{value}</span>
        </p>
      ))}
    </div>
  );
}

type LegendProps = {
  items: readonly { name: string; colour: string; dash?: string }[];
  mark: "line" | "square";
};

/** Which colour stands for what, above a plot with two or more series. */
export function Legend({ items, mark }: LegendProps) {
  if (items.length < 2) return null;
  return (
    <ul
      aria-label="Legend"
      className="mb-sm flex max-h-[44px] flex-wrap gap-x-lg gap-y-xxs overflow-y-auto text-caption text-on-surface-muted"
    >
      {items.map(({ name, colour, dash }) => (
        <li key={name} className="flex min-w-0 items-center gap-sm">
          {mark === "line" ? (
            <svg aria-hidden="true" width={dash ? 20 : 10} height={2} className="shrink-0">
              <line
                x2={dash ? 20 : 10}
                y1={1}
                y2={1}
                stroke={colour}
                strokeWidth={2}
                strokeDasharray={dash}
              />
            </svg>
          ) : (
            <span
              aria-hidden="true"
              className="size-[8px] shrink-0"
              style={{ background: colour }}
            />
          )}
          <span className="truncate">{name}</span>
        </li>
      ))}
    </ul>
  );
}
