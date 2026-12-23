import { z } from "zod";
import { id, moment } from "./common";

export const notification = z.object({
  id,
  kind: z.enum(["approval_needed", "run_failed", "approval_timed_out", "unhandled_file"]),
  title: z.string(),
  body: z.string(),
  run_id: id.nullable(),
  approval_id: id.nullable(),
  file_id: id.nullable(),
  read_at: moment.nullable(),
  created_at: moment,
});

export const notificationList = z.object({
  notifications: z.array(notification),
  next: id.nullable(),
});

export const unreadCount = z.object({ unread: z.number() });

export type Notification = z.infer<typeof notification>;
export type NotificationList = z.infer<typeof notificationList>;
