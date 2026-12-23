import { z } from "zod";

// zod would otherwise build its checks with `new Function`, which the page's policy forbids.
z.config({ jitless: true });

export const id = z.uuid();
export const moment = z.iso.datetime({ offset: true });
