"use client";

import useSWR from "swr";
import { getNotifications, getUnreadCount } from "@/lib/api/notifications";

const REFRESH_MS = 20_000;

export const useUnreadCount = () =>
  useSWR("/notifications/unread-count", getUnreadCount, { refreshInterval: REFRESH_MS });

/** @param isOpen Whether anyone is looking; nothing is read until then. */
export const useNotifications = (isOpen: boolean) =>
  useSWR(isOpen ? "/notifications" : null, getNotifications);
