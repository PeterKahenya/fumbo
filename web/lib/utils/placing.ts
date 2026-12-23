/** Moving and resizing the widgets of a dashboard from the keyboard. */

import { verticalCompactor } from "react-grid-layout/core";
import type { PlacedWidget } from "@/lib/types/dashboards";
import { GRID_COLUMNS } from "@/lib/types/widgets";

export const MIN_WIDTH = 2;
export const MIN_HEIGHT = 2;

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

/**
 * Move or resize a widget one step with an arrow key.
 *
 * Widgets have no gaps above them, so up and down change places with the next widget there.
 *
 * @param places Where all the widgets are.
 * @param id The widget to change.
 * @param key The key that was pressed.
 * @param isResizing Whether it changes the size instead of the place.
 * @returns Where the widgets are now that are somewhere else, or null for any other key.
 */
export function nudge(
  places: readonly PlacedWidget[],
  id: string,
  key: string,
  isResizing: boolean,
): PlacedWidget[] | null {
  const step = ARROWS[key];
  const subject = places.find((place) => place.id === id);
  if (!step || !subject) return null;
  const [across, down] = step;
  const { x, w, h } = subject;
  if (isResizing) {
    const size = {
      w: within(w + across, MIN_WIDTH, GRID_COLUMNS - x),
      h: Math.max(MIN_HEIGHT, h + down),
    };
    return settled(places, replaced(places, { ...subject, ...size }));
  }
  if (across) {
    const to = within(x + across, 0, GRID_COLUMNS - w);
    return settled(places, replaced(places, { ...subject, x: to }));
  }
  return settled(places, down > 0 ? movedDown(places, subject) : movedUp(places, subject));
}

const within = (value: number, least: number, most: number): number =>
  Math.min(most, Math.max(least, value));

const replaced = (places: readonly PlacedWidget[], changed: PlacedWidget): PlacedWidget[] =>
  places.map((place) => (place.id === changed.id ? changed : place));

/** Whether two widgets have a column in common, so that one can be above the other. */
const share = (one: PlacedWidget, other: PlacedWidget): boolean =>
  one.x < other.x + other.w && other.x < one.x + one.w;

function movedDown(places: readonly PlacedWidget[], subject: PlacedWidget): PlacedWidget[] {
  const next = places
    .filter((place) => share(place, subject) && place.y >= subject.y + subject.h)
    .toSorted((a, b) => a.y - b.y)[0];
  return next ? inserted(places, subject, next.y + next.h) : [...places];
}

function movedUp(places: readonly PlacedWidget[], subject: PlacedWidget): PlacedWidget[] {
  const next = places
    .filter((place) => share(place, subject) && place.y + place.h <= subject.y)
    .toSorted((a, b) => b.y - a.y)[0];
  return next ? inserted(places, subject, next.y) : [...places];
}

/** Put a widget at a row, making room for it by moving down everything from there on. */
const inserted = (
  places: readonly PlacedWidget[],
  subject: PlacedWidget,
  row: number,
): PlacedWidget[] =>
  places.map((place) => {
    if (place.id === subject.id) return { ...place, y: row };
    return place.y >= row ? { ...place, y: place.y + subject.h } : place;
  });

/** Close the gaps and part what overlaps, as the grid does, and keep what changed. */
function settled(before: readonly PlacedWidget[], after: PlacedWidget[]): PlacedWidget[] {
  const layout = after.map(({ id, ...place }) => ({ i: id, ...place }));
  return verticalCompactor.compact(layout, GRID_COLUMNS).flatMap(({ i: id, x, y, w, h }) => {
    const was = before.find((place) => place.id === id);
    const isSame = was && was.x === x && was.y === y && was.w === w && was.h === h;
    return isSame ? [] : [{ id, x, y, w, h }];
  });
}
