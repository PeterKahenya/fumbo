import { z } from "zod";
import { role } from "./auth";
import { id, moment } from "./common";

export const user = z.object({
  id,
  name: z.string(),
  email: z.string(),
  role,
  is_active: z.boolean(),
  must_change_password: z.boolean(),
  last_login_at: moment.nullable(),
  created_at: moment,
});

export const userList = z.object({ users: z.array(user) });
export const temporaryPassword = z.object({ user, temporary_password: z.string() });

export type User = z.infer<typeof user>;
export type TemporaryPassword = z.infer<typeof temporaryPassword>;
/** The roles that can be given. There is only ever one superuser. */
export type GivenRole = "admin" | "explorer";
