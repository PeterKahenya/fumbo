import { settings, type Settings, type SettingsChange } from "@/lib/types/settings";
import { request } from "./client";

export const getSettings = (): Promise<Settings> => request(settings, { url: "/settings" });

export const changeSettings = (change: SettingsChange): Promise<Settings> =>
  request(settings, { method: "patch", url: "/settings", data: change });

export const completeSetup = (): Promise<Settings> =>
  request(settings, { method: "post", url: "/setup/complete" });
