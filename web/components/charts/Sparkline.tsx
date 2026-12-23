import { line, scaleLinear } from "d3";

const [WIDTH, HEIGHT] = [100, 24];

/** The shape of some figures over time, without any of them. The words beside it say the rest. */
export function Sparkline({ values, className = "" }: { values: number[]; className?: string }) {
  if (values.length < 2) return null;
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const x = scaleLinear([0, values.length - 1], [1, WIDTH - 1]);
  const y = scaleLinear([low, high === low ? low + 1 : high], [HEIGHT - 2, 2]);
  const points = values.map((value, index): [number, number] => [x(index), y(value)]);
  return (
    <svg
      aria-hidden="true"
      data-testid="sparkline"
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      preserveAspectRatio="none"
      className={`block w-full ${className}`}
    >
      <path
        d={line()(points)!}
        fill="none"
        stroke="var(--color-series-1)"
        strokeWidth={1.5}
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
