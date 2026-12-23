import { z } from "zod";
import { id } from "./common";

export const role = z.enum(["superuser", "admin", "explorer"]);

export const signedInUser = z.object({
  id,
  name: z.string(),
  email: z.string(),
  role,
  must_change_password: z.boolean(),
});

export const authConfig = z.object({ self_signup_enabled: z.boolean() });

export type Role = z.infer<typeof role>;
export type SignedInUser = z.infer<typeof signedInUser>;
export type AuthConfig = z.infer<typeof authConfig>;

/** Whether someone sees the admin screens. The superuser is an admin too. */
export const isAdmin = (user: Pick<SignedInUser, "role">): boolean => user.role !== "explorer";
