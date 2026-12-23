import { create } from "zustand";
import { ApiError } from "@/lib/api/client";
import { changeDashboard } from "@/lib/api/dashboards";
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
  /** Save what is waiting now. */
  save: () => Promise<void>;
  /** Start afresh, dropping what wasn't saved. */
  forget: () => void;
};

let waiting: { dashboardId: string; places: Places } | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;

const byId = (moved: readonly PlacedWidget[]): Places =>
  Object.fromEntries(moved.map((place) => [place.id, place]));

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
  save: async () => {
    clearTimeout(timer);
    if (!waiting) return;
    const sent = waiting;
    waiting = null;
    try {
      await changeDashboard(sent.dashboardId, { layout: Object.values(sent.places) });
      set({ problem: null });
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      const since = waiting as typeof sent | null;
      if (!since || since.dashboardId === sent.dashboardId) {
        waiting = { ...sent, places: { ...sent.places, ...since?.places } }; // later moves win
      }
      set({ problem });
    }
  },
  forget: () => {
    clearTimeout(timer);
    waiting = null;
    set({ places: {}, problem: null });
  },
}));
