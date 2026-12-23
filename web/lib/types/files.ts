import { z } from "zod";
import { id, moment } from "./common";

export const file = z.object({
  id,
  name: z.string(),
  watched_path: z.string().nullable(),
  size_bytes: z.number(),
  mime_type: z.string().nullable(),
  status: z.enum(["new", "handled", "unhandled", "ignored"]),
  discovered_at: moment,
});

export const fileList = z.object({ files: z.array(file) });

export type StoredFile = z.infer<typeof file>;
