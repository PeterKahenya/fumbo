"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import { IconButton } from "@/components/ui/Button";
import { Empty, Loaded } from "@/components/ui/states";
import { PAGE_ROWS } from "@/lib/api/data";
import { useRows } from "@/lib/hooks/useCatalogue";
import type { TableSummary } from "@/lib/types/catalogue";
import type { RowPage } from "@/lib/types/data";
import { formatNumber } from "@/lib/utils/format";
import { formatValue, isFigure } from "@/lib/utils/values";
import { ProvenanceTip } from "./ProvenanceTip";

type RowsProps = {
  tableId: string;
  title: string;
  /** How many rows there are in all, where that's known. */
  total?: Pick<TableSummary, "row_count" | "row_count_is_estimate">;
};

/** The rows of a table, the newest first, each value with where it came from. */
export function Rows({ tableId, title, total }: RowsProps) {
  // The row each page so far came after, since the service pages by the last row seen.
  const [starts, setStarts] = useState<(number | undefined)[]>([undefined]);
  const { data, error, mutate, isLoading } = useRows(tableId, starts.at(-1));
  return (
    <Loaded data={data} error={error} onRetry={mutate}>
      {({ columns, rows, next }) => {
        if (!rows.length) return <Empty title="No rows yet">A run hasn&apos;t stored any.</Empty>;
        const first = (starts.length - 1) * PAGE_ROWS + 1;
        const of = total
          ? ` of ${total.row_count_is_estimate ? "about " : ""}${formatNumber(total.row_count)}`
          : "";
        return (
          <div className="flex min-h-0 flex-1 flex-col">
            <ValueGrid
              key={starts.length}
              tableId={tableId}
              title={title}
              columns={columns}
              rows={rows}
            />
            <div className="flex items-center gap-md border-t border-line px-lg py-sm text-caption text-on-surface-subtle">
              <span>
                {`Rows ${formatNumber(first)}–${formatNumber(first + rows.length - 1)}${of}, newest first`}
              </span>
              <span className="ml-auto flex">
                <IconButton
                  icon="chevron-left"
                  label="Previous page"
                  disabled={starts.length === 1}
                  onClick={() => setStarts((now) => now.slice(0, -1))}
                />
                <IconButton
                  icon="chevron-right"
                  label="Next page"
                  disabled={next === null || isLoading}
                  onClick={() => setStarts((now) => [...now, next!])}
                />
              </span>
            </div>
          </div>
        );
      }}
    </Loaded>
  );
}

const [OPEN_AFTER_MS, CLOSE_AFTER_MS] = [250, 200];
const STEPS: Record<string, [number, number]> = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

type Shown = { cell: HTMLElement; row: number; column: number };
type ValueGridProps = Pick<RowPage, "columns" | "rows"> & { tableId: string; title: string };

/** Values that can be pointed at, focused or clicked to see their source. */
function ValueGrid({ tableId, title, columns, rows }: ValueGridProps) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [current, setCurrent] = useState("0:0");
  const isPinned = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const stop = () => clearTimeout(timer.current);

  const close = useCallback(() => {
    clearTimeout(timer.current);
    isPinned.current = false;
    setShown(null);
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);

  useEffect(() => {
    if (!shown) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") return;
      const tip = document.getElementById("provenance");
      if (tip?.contains(document.activeElement)) shown.cell.focus();
      close();
    };
    const onPress = (event: Event) => {
      const target = event.target as Node;
      const tip = document.getElementById("provenance");
      if (!tip?.contains(target) && !shown.cell.contains(target)) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [shown, close]);

  function show(event: { target: EventTarget }): boolean {
    const cell = (event.target as HTMLElement).closest<HTMLElement>("[data-cell]");
    if (!cell) return false;
    const [row, column] = cell.dataset.cell!.split(":").map(Number) as [number, number];
    stop();
    setShown((now) => (now?.cell === cell ? now : { cell, row, column }));
    return true;
  }

  const closeSoon = () => {
    stop();
    if (!isPinned.current) timer.current = setTimeout(close, CLOSE_AFTER_MS);
  };

  function onKeyDown(event: KeyboardEvent<HTMLElement>): void {
    const cell = event.target as HTMLElement;
    const place = cell.dataset.cell?.split(":").map(Number) as [number, number] | undefined;
    if (!place) return;
    if (event.key === "Enter") {
      isPinned.current = true;
      if (!shown) show(event);
      requestAnimationFrame(() => document.getElementById("provenance")?.focus());
      return;
    }
    const step = STEPS[event.key];
    if (!step) return;
    event.preventDefault();
    const next = `${place[0] + step[0]}:${place[1] + step[1]}`;
    event.currentTarget.querySelector<HTMLElement>(`[data-cell="${next}"]`)?.focus();
  }

  const events = {
    onKeyDown,
    onFocus: (event: FocusEvent<HTMLElement>) => {
      setCurrent((event.target as HTMLElement).dataset.cell ?? current);
      isPinned.current = false;
      show(event);
    },
    onBlur: (event: FocusEvent<HTMLElement>) => {
      const to = event.relatedTarget as HTMLElement | null;
      if (!to?.closest("#provenance")) closeSoon();
    },
    onClick: (event: React.MouseEvent<HTMLElement>) => {
      isPinned.current = show(event);
    },
    onPointerOver: (event: PointerEvent<HTMLElement>) => {
      if (isPinned.current || event.pointerType === "touch") return;
      stop();
      const { target } = event;
      timer.current = setTimeout(() => show({ target }), OPEN_AFTER_MS);
    },
    onPointerLeave: closeSoon,
  };

  return (
    <div className="min-h-0 flex-1 overflow-auto">
      <table role="grid" aria-label={title} className="data-table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.id}
                scope="col"
                title={column.description}
                className={isFigure(column) ? "num" : undefined}
              >
                {column.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody {...events}>
          {rows.map((row, r) => (
            <tr key={row.id}>
              {row.values.map((value, c) => (
                <td
                  key={columns[c]!.id}
                  data-cell={`${r}:${c}`}
                  tabIndex={current === `${r}:${c}` ? 0 : -1}
                  className={`max-w-[420px] cursor-help truncate outline-offset-[-2px] ${isFigure(columns[c]!) ? "num" : ""} ${shown?.row === r && shown.column === c ? "!bg-accent-tint" : ""}`}
                >
                  {formatValue(value, columns[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {shown && rows[shown.row] && (
        <ProvenanceTip
          key={`${rows[shown.row]!.id} ${shown.column}`}
          of={{ tableId, rowId: rows[shown.row]!.id, columnId: columns[shown.column]!.id }}
          cell={shown.cell}
          title={`${columns[shown.column]!.title} · ${title}`}
          column={columns[shown.column]!}
          onEnter={stop}
          onLeave={closeSoon}
        />
      )}
    </div>
  );
}
