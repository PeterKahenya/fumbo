"use client";

import "react-grid-layout/css/styles.css";
import type { KeyboardEvent } from "react";
import { GridLayout, useContainerWidth, type Layout } from "react-grid-layout";
import { Chip } from "@/components/ui/Chip";
import { ButtonLink, IconButton } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { useWidgetData } from "@/lib/hooks/useDashboards";
import type { PlacedWidget, TimeRange, Widget } from "@/lib/types/dashboards";
import { chartSpec, GRID_COLUMNS, type Place } from "@/lib/types/widgets";
import { needsData, WidgetCard } from "./WidgetCard";

const [ROW_HEIGHT, GAP] = [64, 8];
const FIRST_WIDTH = 1_160;
const MIN_SIZE = { minW: 2, minH: 2 };
/** Below this a dashboard is one column, in reading order, and can't be rearranged. */
export const NARROW_PX = 720;

type Editing = {
  onMove: (moved: PlacedWidget[]) => void;
  onRemove: (widget: Widget) => void;
};

type WidgetGridProps = {
  dashboardId: string;
  widgets: readonly Widget[];
  /** The time range someone picked, or the dashboard's own. */
  range?: TimeRange;
  /** Given while someone arranges it. */
  editing?: Editing;
  /** Whether each chart offers to ask about its table. */
  canAsk?: boolean;
  /** Where widgets were moved to since they were read. */
  places?: Record<string, PlacedWidget>;
};

const heightOf = (rows: number): number => rows * (ROW_HEIGHT + GAP) - GAP;

/** The widgets of a dashboard, each in its place. */
export function WidgetGrid({
  dashboardId,
  widgets,
  range,
  editing,
  canAsk = false,
  places = {},
}: WidgetGridProps) {
  const {
    width: measured,
    containerRef,
    mounted,
  } = useContainerWidth({ measureBeforeMount: true });
  const width = measured || FIRST_WIDTH; // what isn't laid out yet has none
  const placeOf = ({ id, layout }: Widget): Place => {
    const { x, y, w, h } = places[id] ?? layout;
    return { x, y, w, h };
  };
  const draw = (widget: Widget) => (
    <GridWidget
      widget={widget}
      place={placeOf(widget)}
      dashboardId={dashboardId}
      range={range}
      editing={editing}
      canAsk={canAsk}
    />
  );
  const inOrder = widgets.toSorted((a, b) => {
    const [one, other] = [placeOf(a), placeOf(b)];
    return one.y - other.y || one.x - other.x;
  });

  /** Keep where things ended up: moving one can push others along. */
  function keep(layout: Layout): void {
    if (!editing) return;
    const moved = layout.flatMap(({ i: id, x, y, w, h }) => {
      const widget = widgets.find((one) => one.id === id);
      if (!widget) return [];
      const now = placeOf(widget);
      const isSame = now.x === x && now.y === y && now.w === w && now.h === h;
      return isSame ? [] : [{ id, x, y, w, h }];
    });
    if (moved.length) editing.onMove(moved);
  }

  return (
    <div ref={containerRef} className="min-w-0">
      {!mounted ? null : width < NARROW_PX ? (
        <div className="flex flex-col gap-gutter">
          {inOrder.map((widget) => (
            <div key={widget.id} style={{ height: heightOf(placeOf(widget).h) }}>
              {draw(widget)}
            </div>
          ))}
        </div>
      ) : (
        <GridLayout
          width={width}
          layout={inOrder.map((widget) => ({ i: widget.id, ...placeOf(widget), ...MIN_SIZE }))}
          gridConfig={{
            cols: GRID_COLUMNS,
            rowHeight: ROW_HEIGHT,
            margin: [GAP, GAP],
            containerPadding: [0, 0],
          }}
          dragConfig={{ enabled: Boolean(editing), handle: ".widget-handle" }}
          resizeConfig={{ enabled: Boolean(editing) }}
          onLayoutChange={keep}
        >
          {inOrder.map((widget) => (
            <div key={widget.id}>{draw(widget)}</div>
          ))}
        </GridLayout>
      )}
    </div>
  );
}

type GridWidgetProps = {
  widget: Widget;
  place: Place;
  dashboardId: string;
  range: TimeRange | undefined;
  editing: Editing | undefined;
  canAsk: boolean;
};

/** The table a chart draws, for one that draws a single table. */
function tableOf(spec: unknown): string | null {
  const { data } = chartSpec.safeParse(spec);
  if (!data) return null;
  if ("sql" in data.query)
    return data.query.table_ids.length === 1 ? data.query.table_ids[0]! : null;
  return data.query.table_id;
}

function GridWidget({ widget, place, dashboardId, range, editing, canAsk }: GridWidgetProps) {
  const { id, title, spec, origin } = widget;
  const askable = canAsk && tableOf(spec);
  const { data, error, mutate } = useWidgetData(dashboardId, needsData(spec) ? id : null, range);
  return (
    <WidgetCard
      title={title}
      spec={spec}
      data={data}
      error={error}
      onRetry={mutate}
      isEditing={Boolean(editing)}
      handle={
        editing && (
          <button
            type="button"
            aria-label={`Move ${title}. Use the arrow keys to move it, with Shift to resize it`}
            title="Drag to move"
            onKeyDown={(event) => {
              const next = nudge(event, place);
              if (next) editing.onMove([{ id, ...next }]);
            }}
            className="widget-handle -ml-xs grid size-[20px] shrink-0 cursor-grab touch-none place-items-center rounded-sm text-on-surface-subtle hover:text-on-surface"
          >
            <Icon name="grip" />
          </button>
        )
      }
      extras={
        <>
          {askable && (
            <ButtonLink
              href={`/interact?table=${askable}`}
              variant="ghost"
              size="small"
              icon="ask"
              aria-label={`Ask about ${title}`}
            >
              Ask
            </ButtonLink>
          )}
          {origin === "pinned_answer" && <Chip icon="pin">Pinned from Ask</Chip>}
          {editing && (
            <IconButton
              icon="close"
              label={`Remove ${title}`}
              onClick={() => editing.onRemove(widget)}
            />
          )}
        </>
      }
    />
  );
}

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

/** Work out where an arrow key puts a widget, or how large it makes it with Shift. */
function nudge(event: KeyboardEvent, { x, y, w, h }: Place): Place | null {
  const step = ARROWS[event.key];
  if (!step) return null;
  event.preventDefault();
  const within = (value: number, least: number, most: number) =>
    Math.min(most, Math.max(least, value));
  if (event.shiftKey) {
    return {
      x,
      y,
      w: within(w + step[0], MIN_SIZE.minW, GRID_COLUMNS - x),
      h: Math.max(MIN_SIZE.minH, h + step[1]),
    };
  }
  return { x: within(x + step[0], 0, GRID_COLUMNS - w), y: Math.max(0, y + step[1]), w, h };
}
