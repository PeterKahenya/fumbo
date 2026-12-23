import { create } from "zustand";
import { ApiError } from "@/lib/api/client";
import { changeDashboard, getDashboard } from "@/lib/api/dashboards";
import type { PlacedWidget } from "@/lib/types/dashboards";

/** How long after the last move a layout is saved, so that a drag is one request. */
export const SAVE_AFTER_MS = 600;

type Places = Record<string, PlacedWidget>;

type DashboardStore = {
  /** Where widgets were moved to, by widget, ahead of what the service last said. */
  places: Places;
  /** Why the last save failed. What it held is sent again with the next one. */
  problem: ApiError | null;
  /** Show widgets in new places at once, and save them soon. */
  move: (dashboardId: string, moved: readonly PlacedWidget[]) => void;
  /** Save what is waiting now, after any save that is under way. */
  save: () => Promise<void>;
  /** Stop keeping a place for a widget that was removed. */
  drop: (widgetId: string) => void;
  /** Start afresh, dropping what wasn't saved. */
  forget: () => void;
};

type Layout = { dashboardId: string; places: Places };

let waiting: Layout | null = null;
/** What couldn't be saved, to send again with the next save. */
let failed: Layout | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let saving: Promise<void> = Promise.resolve();
/** Changes when someone leaves a dashboard, so that a save that ends later says nothing. */
let visit = 0;

const byId = (moved: readonly PlacedWidget[]): Places =>
  Object.fromEntries(moved.map((place) => [place.id, place]));

const without = (places: Places, id: string): Places =>
  Object.fromEntries(Object.entries(places).filter(([key]) => key !== id));

/** Save a layout, leaving out widgets that someone else has removed meanwhile. */
async function send({ dashboardId, places }: Layout): Promise<void> {
  const layout = Object.values(places);
  try {
    await changeDashboard(dashboardId, { layout });
  } catch (problem) {
    if (!(problem instanceof ApiError) || problem.status !== 404) throw problem;
    const { widgets } = await getDashboard(dashboardId);
    const left = layout.filter(({ id }) => widgets.some((widget) => widget.id === id));
    if (left.length === layout.length) throw problem;
    if (left.length) await changeDashboard(dashboardId, { layout: left });
  }
}

export const useDashboardStore = create<DashboardStore>()((set, get) => ({
  places: {},
  problem: null,
  move: (dashboardId, moved) => {
    const places = byId(moved);
    set((now) => ({ places: { ...now.places, ...places } }));
    const before = waiting?.dashboardId === dashboardId ? waiting.places : {};
    waiting = { dashboardId, places: { ...before, ...places } };
    clearTimeout(timer);
    timer = setTimeout(() => void get().save(), SAVE_AFTER_MS);
  },
  save: () => {
    clearTimeout(timer);
    const [moved, during] = [waiting, visit];
    waiting = null;
    async function flush(): Promise<void> {
      const again = during === visit ? failed : null;
      const layout = moved ?? again;
      if (!layout) return;
      if (!Object.keys({ ...again?.places, ...moved?.places }).length) return;
      const all = { ...layout, places: { ...again?.places, ...moved?.places } }; // later moves win
      let problem: ApiError | null = null;
      try {
        await send(all);
      } catch (error) {
        if (!(error instanceof ApiError)) throw error;
        problem = error;
      }
      if (during !== visit) return;
      failed = problem && all;
      set({ problem });
    }
    saving = saving.then(flush, flush);
    return saving;
  },
  drop: (widgetId) => {
    if (waiting) waiting = { ...waiting, places: without(waiting.places, widgetId) };
    if (failed) failed = { ...failed, places: without(failed.places, widgetId) };
    set(({ places }) => ({ places: without(places, widgetId) }));
  },
  forget: () => {
    clearTimeout(timer);
    waiting = failed = null;
    visit += 1;
    set({ places: {}, problem: null });
  },
}));
