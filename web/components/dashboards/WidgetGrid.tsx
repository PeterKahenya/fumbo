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
import { MIN_HEIGHT, MIN_WIDTH, nudge } from "@/lib/utils/placing";
import { needsData, WidgetCard } from "./WidgetCard";

const [ROW_HEIGHT, GAP] = [64, 8];
const FIRST_WIDTH = 1_160;
const MIN_SIZE = { minW: MIN_WIDTH, minH: MIN_HEIGHT };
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
      dashboardId={dashboardId}
      range={range}
      editing={editing}
      canAsk={canAsk}
      onKey={(event) => press(widget.id, event)}
    />
  );
  const inOrder = widgets.toSorted((a, b) => {
    const [one, other] = [placeOf(a), placeOf(b)];
    return one.y - other.y || one.x - other.x;
  });

  /** Keep where things were left after a drag, which can push others along. */
  function keep(layout: Layout): void {
    const moved = layout.flatMap(({ i: id, x, y, w, h }) => {
      const widget = widgets.find((one) => one.id === id);
      const was = widget && placeOf(widget);
      const isSame = was?.x === x && was.y === y && was.w === w && was.h === h;
      return isSame ? [] : [{ id, x, y, w, h }];
    });
    if (moved.length) editing?.onMove(moved);
  }

  /** Do what a key says to a widget, and tell whether that key does anything. */
  function press(id: string, { key, shiftKey }: KeyboardEvent): boolean {
    const places = widgets.map((widget) => ({ id: widget.id, ...placeOf(widget) }));
    const moved = nudge(places, id, key, shiftKey);
    if (moved?.length) editing?.onMove(moved);
    return moved !== null;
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
          // Not `onLayoutChange`: it also tells of layouts that have since been replaced.
          onDragStop={keep}
          onResizeStop={keep}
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
  dashboardId: string;
  range: TimeRange | undefined;
  editing: Editing | undefined;
  canAsk: boolean;
  onKey: (event: KeyboardEvent) => boolean;
};

/** The table a chart draws, for one that draws a single table. */
function tableOf(spec: unknown): string | null {
  const { data } = chartSpec.safeParse(spec);
  if (!data) return null;
  if ("sql" in data.query)
    return data.query.table_ids.length === 1 ? data.query.table_ids[0]! : null;
  return data.query.table_id;
}

function GridWidget({ widget, dashboardId, range, editing, canAsk, onKey }: GridWidgetProps) {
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
              if (onKey(event)) event.preventDefault();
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
