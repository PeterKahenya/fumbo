import { notificationList, unreadCount, type NotificationList } from "@/lib/types/notifications";
import { request, send } from "./client";

const SHOWN = 20;

export const getNotifications = (): Promise<NotificationList> =>
  request(notificationList, { url: "/notifications", params: { limit: SHOWN } });

export const getUnreadCount = async (): Promise<number> =>
  (await request(unreadCount, { url: "/notifications/unread-count" })).unread;

export const markRead = (id: string): Promise<void> =>
  send({ method: "post", url: `/notifications/${id}/read` });
