import type { Plot } from "@/lib/utils/charts";

/** Bars of named things lying down, so that long names can be read, with each figure beside. */
export function NameBars({ title, plot }: { title: string; plot: Plot }) {
  const { colour, values } = plot.series[0]!;
  const known = values.map((value) => value ?? 0);
  const [low, high] = [Math.min(0, ...known), Math.max(0, ...known)];
  const share = (value: number) => (Math.abs(value) / (high - low || 1)) * 100;
  return (
    <ul
      aria-label={title}
      className="grid min-h-0 flex-1 auto-rows-min grid-cols-[minmax(60px,auto)_1fr_auto] items-center gap-x-lg gap-y-md overflow-y-auto"
    >
      {plot.xs.map(({ key, label }, index) => (
        <li key={key} className="col-span-3 grid grid-cols-subgrid items-center">
          <span className="max-w-[180px] truncate text-caption text-on-surface-muted" title={label}>
            {label}
          </span>
          <span
            aria-hidden="true"
            className="relative h-[12px] min-w-[40px] rounded-sm bg-baseline"
          >
            <span
              className={`absolute inset-y-0 ${known[index]! < 0 ? "rounded-l-sm" : "rounded-r-sm"}`}
              style={{
                background: known[index]! < 0 ? "var(--color-down)" : colour,
                left: `${share(known[index]! < 0 ? low - known[index]! : low)}%`,
                width: `${share(known[index]!)}%`,
              }}
            />
          </span>
          <span className="figure text-right text-caption">{plot.write(values[index]!)}</span>
        </li>
      ))}
    </ul>
  );
}
