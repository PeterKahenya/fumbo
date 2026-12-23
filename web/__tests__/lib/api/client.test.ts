import { AxiosError, AxiosHeaders, type AxiosAdapter } from "axios";
import { beforeEach, expect, test, vi } from "vitest";
import { z } from "zod";
import { ApiError, client, request } from "@/lib/api/client";
import { goTo } from "@/lib/utils/navigate";

vi.mock("@/lib/utils/navigate");

const greeting = z.object({ hello: z.string() });

function answer(status: number, data: unknown): void {
  const adapter: AxiosAdapter = async (config) => {
    const response = { status, data, statusText: "", headers: {}, config };
    if (status < 400) return response;
    throw new AxiosError("refused", undefined, config, null, response);
  };
  client.defaults.adapter = adapter;
}

beforeEach(() => vi.clearAllMocks());

test("an answer comes back in the shape that was asked for", async () => {
  answer(200, { hello: "there", extra: 1 });
  await expect(request(greeting, { url: "/greeting" })).resolves.toEqual({ hello: "there" });
});

test("an answer in another shape is an error people can read", async () => {
  answer(200, { hello: 4 });
  await expect(request(greeting, { url: "/greeting" })).rejects.toMatchObject({
    code: "unexpected_answer",
    message: "Fumbo's answer didn't make sense. Reload the page and try again.",
  });
});

test("a refusal carries the service's code, message and fields", async () => {
  answer(422, { code: "invalid", message: "Fix it.", fields: { email: "Give an email." } });
  const refusal = await request(greeting, { url: "/greeting" }).catch((error: unknown) => error);
  expect(refusal).toBeInstanceOf(ApiError);
  expect(refusal).toMatchObject({
    status: 422,
    code: "invalid",
    message: "Fix it.",
    fields: { email: "Give an email." },
  });
});

test("a session that has ended leads to signing in", async () => {
  answer(401, { code: "not_signed_in", message: "Sign in to continue." });
  await expect(request(greeting, { url: "/greeting" })).rejects.toThrow("Sign in to continue.");
  expect(goTo).toHaveBeenCalledWith("/login");
});

test("a wrong password stays on the page", async () => {
  answer(401, { code: "wrong_credentials", message: "That email and password don't match." });
  await expect(request(greeting, { url: "/greeting" })).rejects.toThrow("don't match");
  expect(goTo).not.toHaveBeenCalled();
});

test("a temporary password leads to choosing another", async () => {
  answer(403, { code: "password_change_required", message: "Choose your own password first." });
  await expect(request(greeting, { url: "/greeting" })).rejects.toThrow("Choose your own");
  expect(goTo).toHaveBeenCalledWith("/change-password");
});

test("no answer at all says what to do", async () => {
  client.defaults.adapter = async (config) => {
    throw new AxiosError("Network Error", "ERR_NETWORK", {
      ...config,
      headers: new AxiosHeaders(),
    });
  };
  await expect(request(greeting, { url: "/greeting" })).rejects.toMatchObject({
    code: "unreachable",
    message: "Fumbo can't be reached. Check your connection and try again.",
  });
});

test("an answer that isn't Fumbo's own doesn't show its insides", async () => {
  answer(502, "<html>Bad gateway</html>");
  await expect(request(greeting, { url: "/greeting" })).rejects.toMatchObject({
    code: "unreachable",
  });
});
