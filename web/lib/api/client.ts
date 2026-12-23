import axios, { type AxiosRequestConfig } from "axios";
import { z } from "zod";
import { goTo } from "@/lib/utils/navigate";

/** A refusal, in words people can read. */
export class ApiError extends Error {
  constructor(
    /** The HTTP status; 0 when no answer came. */
    readonly status: number,
    /** A short, stable name for the problem, such as `email_taken`. */
    readonly code: string,
    message: string,
    /** For a form, what to fix in each field. */
    readonly fields: Readonly<Record<string, string>> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const refusal = z.object({
  code: z.string(),
  message: z.string(),
  fields: z.record(z.string(), z.string()).optional(),
});

/** Where a refusal sends people, whatever they were doing. */
const DETOURS: Partial<Record<string, string>> = {
  not_signed_in: "/login",
  password_change_required: "/change-password",
};

export const client = axios.create({
  baseURL: "/api",
  withCredentials: true,
  paramsSerializer: { indexes: null }, // `status=failed&status=running`, as the service reads it
});

client.interceptors.response.use(undefined, (error: unknown) => {
  const response = axios.isAxiosError(error) ? error.response : undefined;
  return Promise.reject(refusalOf(response?.status ?? 0, response?.data));
});

/**
 * Turn a failed request into words, and send people on if they have to go elsewhere first.
 *
 * @param status The HTTP status; 0 when no answer came.
 * @param data What came with it. What isn't Fumbo's own answer is never shown.
 */
export function refusalOf(status: number, data?: unknown): ApiError {
  const parsed = refusal.safeParse(data);
  if (!parsed.success) {
    return new ApiError(
      status,
      "unreachable",
      "Fumbo can't be reached. Check your connection and try again.",
    );
  }
  const { code, message, fields } = parsed.data;
  const detour = DETOURS[code];
  if (detour) goTo(detour);
  return new ApiError(status, code, message, fields);
}

/**
 * Ask the service for something, and check that the answer has the shape it should.
 *
 * @throws {ApiError} When the service refuses, can't be reached, or answers in another shape.
 */
export async function request<T>(schema: z.ZodType<T>, config: AxiosRequestConfig): Promise<T> {
  const { data } = await client.request<unknown>(config);
  const parsed = schema.safeParse(data);
  if (parsed.success) return parsed.data;
  throw new ApiError(
    0,
    "unexpected_answer",
    "Fumbo's answer didn't make sense. Reload the page and try again.",
  );
}

/** Ask the service to do something that has no answer. */
export async function send(config: AxiosRequestConfig): Promise<void> {
  await client.request(config);
}
