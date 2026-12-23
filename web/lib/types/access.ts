import { z } from "zod";
import { id } from "./common";

/** An explorer, and the tables they were given besides those open to everyone. */
export const explorerAccess = z.object({
  id,
  name: z.string(),
  email: z.string(),
  table_ids: z.array(id),
});

export const accessList = z.object({ explorers: z.array(explorerAccess) });

export type ExplorerAccess = z.infer<typeof explorerAccess>;
