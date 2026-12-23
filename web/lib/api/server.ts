import { cookies } from "next/headers";
import type { z } from "zod";

const LOAD_TIMEOUT_MS = 10_000;

/**
 * Ask the service for something while a page is being built, as the person asking for the page.
 *
 * @returns The answer, or null if the service refused.
 * @throws When the service can't be reached or answers in another shape.
 */
export async function load<T>(schema: z.ZodType<T>, path: string): Promise<T | null> {
  const response = await fetch(`${process.env.SERVICE_URL}/api${path}`, {
    headers: { cookie: (await cookies()).toString() },
    cache: "no-store",
    signal: AbortSignal.timeout(LOAD_TIMEOUT_MS),
  });
  if (response.status >= 500) throw new Error(`The service answered ${response.status}.`);
  return response.ok ? schema.parse(await response.json()) : null;
}
