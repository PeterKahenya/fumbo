import { found, home, type Found, type Home } from "@/lib/types/home";
import { request } from "./client";

export const getHome = (): Promise<Home> => request(home, { url: "/home" });

/** Find tables and dashboards by a few words, and for admins tasks and runs. */
export const search = (q: string): Promise<Found> =>
  request(found, { url: "/search", params: { q } });
