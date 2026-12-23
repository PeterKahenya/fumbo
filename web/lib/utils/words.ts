/** The words for what the service names with codes. */

import type { Role } from "@/lib/types/auth";

export const ROLE_NAMES: Record<Role, string> = {
  superuser: "Superuser",
  admin: "Admin",
  explorer: "Explorer",
};
