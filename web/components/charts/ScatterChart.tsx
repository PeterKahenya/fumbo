"use client";

import { scaleLinear } from "d3";
import { useState, type PointerEvent } from "react";
import { useSize } from "@/lib/hooks/useSize";
import type { ChartSpec, QueryResult } from "@/lib/types/widgets";
import { gridOf, pointsOf, writeTicks } from "@/lib/utils/charts";
import { countOf } from "@/lib/utils/format";
import { ChartTooltip, FIRST_SIZE, GridLines, Legend, roomFor } from "./parts";

const TOP = 22; // the name of the upright axis is above it
const BOTTOM = 36;
const NEAR = 24;

type ScatterChartProps = { title: string; spec: ChartSpec; result: QueryResult };

/** A dot for each row, to see how two figures go together. */
export function ScatterChart({ title, spec, result }: ScatterChartProps) {
  const { points, colours, xTitle, yTitle, writeX, writeY } = pointsOf(spec, result);
  const [frame, { width, height }] = useSize<HTMLDivElement>(FIRST_SIZE);
  const [pointed, setPointed] = useState<number | null>(null);
  const across = gridOf(points.map((point) => point.x));
  const up = gridOf(points.map((point) => point.y));
  const left = roomFor(writeTicks(up.ticks));
  const x = scaleLinear([across.min, across.max], [left + 6, width - 12]);
  const y = scaleLinear([up.min, up.max], [height - BOTTOM, TOP]);
  const at = pointed === null ? null : points[pointed];

  function point(event: PointerEvent<SVGSVGElement>): void {
    const frameAt = event.currentTarget.getBoundingClientRect();
    const [px, py] = [event.clientX - frameAt.left, event.clientY - frameAt.top];
    const distances = points.map((one) => Math.hypot(x(one.x) - px, y(one.y) - py));
    const nearest = Math.min(...distances);
    setPointed(nearest <= NEAR ? distances.indexOf(nearest) : null);
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Legend mark="square" items={[...colours].map(([name, colour]) => ({ name, colour }))} />
      <div ref={frame} className="relative min-h-0 flex-1">
        <svg
          role="img"
          aria-label={`${title}. Scatter chart of ${yTitle} by ${xTitle}, ${countOf(points.length, "point")}`}
          width={width}
          height={height}
          className="absolute inset-0"
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => setPointed(null)}
        >
          <GridLines grid={up} left={left} right={width - 8} y={y} />
          <g className="fill-on-surface-subtle text-axis-tick">
            <text x={0} y={10}>
              {yTitle}
            </text>
            <text x={width - 8} y={height - 4} textAnchor="end">
              {xTitle}
            </text>
            {across.ticks.map((tick) => (
              <text key={tick} x={x(tick)} y={height - 20} textAnchor="middle" className="figure">
                {writeX(tick)}
              </text>
            ))}
          </g>
          {points.map((one, index) => (
            <circle
              key={index}
              cx={x(one.x)}
              cy={y(one.y)}
              r={index === pointed ? 6 : 4}
              fill={colours.get(one.series)}
              stroke="var(--color-surface-card)"
              strokeWidth={2}
            />
          ))}
        </svg>
        {at && (
          <ChartTooltip
            x={x(at.x)}
            y={Math.min(y(at.y), height - 90)}
            width={width}
            title={at.series === yTitle ? title : at.series}
            rows={[
              { name: xTitle, value: writeX(at.x) },
              { name: yTitle, value: writeY(at.y) },
            ]}
          />
        )}
      </div>
    </div>
  );
}
