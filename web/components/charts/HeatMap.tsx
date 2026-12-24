import type { ChartSpec, QueryResult } from "@/lib/types/widgets";
import { cellsOf, tickIndexes } from "@/lib/utils/charts";

type HeatMapProps = { title: string; spec: ChartSpec; result: QueryResult };

const MAX_NAMED_COLUMNS = 8;
const SHADES = [1, 2, 3, 4, 5];

/** A grid of shaded cells: the stronger the shade, the larger the figure. */
export function HeatMap({ title, spec, result }: HeatMapProps) {
  const { xs, ys, cells, write } = cellsOf(spec, result);
  const found = new Map(cells.map((cell) => [`${cell.x} ${cell.y}`, cell]));
  const values = cells.map(({ value }) => value);
  const named = new Set(tickIndexes(xs.length, MAX_NAMED_COLUMNS));
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-md">
      <div className="min-h-0 flex-1 overflow-auto">
        <table aria-label={title} className="h-full w-full border-separate border-spacing-[2px]">
          <tbody>
            {ys.map((name, y) => (
              <tr key={name}>
                <th
                  scope="row"
                  className="max-w-[140px] truncate pr-md text-left text-caption font-normal text-on-surface-muted"
                >
                  {name}
                </th>
                {xs.map(({ key, label }, x) => {
                  const cell = found.get(`${x} ${y}`);
                  const words = `${name}, ${label}: ${write(cell?.value ?? Number.NaN)}`;
                  return cell ? (
                    <td
                      key={key}
                      title={words}
                      className="h-[18px] min-w-[6px] rounded-sm hover:outline-1 hover:outline-on-surface"
                      style={{ background: `var(--color-ramp-${cell.shade})` }}
                    >
                      <span className="sr-only">{write(cell.value)}</span>
                    </td>
                  ) : (
                    <td key={key} className="h-[18px] bg-surface-inset" />
                  );
                })}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td />
              {xs.map(({ key, label, short }, x) => (
                <th
                  key={key}
                  scope="col"
                  className="figure max-w-0 overflow-visible text-left text-axis-tick whitespace-nowrap text-on-surface-subtle"
                >
                  {named.has(x) ? (
                    <span title={label}>{short}</span>
                  ) : (
                    <span className="sr-only">{label}</span>
                  )}
                </th>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
      <div className="flex items-center gap-md text-caption text-on-surface-subtle">
        <span aria-hidden="true" className="flex gap-xxs">
          {SHADES.map((shade) => (
            <span
              key={shade}
              className="h-[8px] w-[16px]"
              style={{ background: `var(--color-ramp-${shade})` }}
            />
          ))}
        </span>
        <span className="figure">{`${write(Math.min(...values))} to ${write(Math.max(...values))}`}</span>
      </div>
    </div>
  );
}
