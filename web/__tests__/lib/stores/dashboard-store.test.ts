import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { changeDashboard } from "@/lib/api/dashboards";
import { SAVE_AFTER_MS, useDashboardStore } from "@/lib/stores/dashboard-store";
import { makeDashboard, uuid } from "../../fixtures";

vi.mock("@/lib/api/dashboards");

const store = () => useDashboardStore.getState();
const [D, A, B] = [uuid(300), uuid(301), uuid(302)];
const at = (id: string, x: number) => ({ id, x, y: 0, w: 6, h: 5 });

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  vi.mocked(changeDashboard).mockResolvedValue(makeDashboard());
  store().forget();
});
afterEach(() => {
  vi.useRealTimers();
});

test("moves show at once, and a burst of them is saved as one request", async () => {
  store().move(D, [at(A, 1)]);
  store().move(D, [at(A, 2), at(B, 6)]);
  expect(store().places[A]).toMatchObject({ x: 2 });
  expect(changeDashboard).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(SAVE_AFTER_MS);
  expect(changeDashboard).toHaveBeenCalledExactlyOnceWith(D, { layout: [at(A, 2), at(B, 6)] });
});

test("only what moved since is saved the next time", async () => {
  store().move(D, [at(A, 1)]);
  await vi.advanceTimersByTimeAsync(SAVE_AFTER_MS);
  store().move(D, [at(B, 3)]);
  await vi.advanceTimersByTimeAsync(SAVE_AFTER_MS);
  expect(changeDashboard).toHaveBeenLastCalledWith(D, { layout: [at(B, 3)] });
});

test("what is waiting is saved straight away when someone is done", async () => {
  store().move(D, [at(A, 1)]);
  await store().save();
  expect(changeDashboard).toHaveBeenCalledOnce();
  await store().save();
  expect(changeDashboard).toHaveBeenCalledOnce();
});

test("a layout that couldn't be saved is kept, and tried again with the next move", async () => {
  vi.mocked(changeDashboard).mockRejectedValueOnce(
    new ApiError(0, "unreachable", "No connection."),
  );
  store().move(D, [at(A, 1)]);
  await store().save();
  expect(store().problem?.message).toBe("No connection.");
  store().move(D, [at(B, 2)]);
  await store().save();
  expect(changeDashboard).toHaveBeenLastCalledWith(D, { layout: [at(A, 1), at(B, 2)] });
  expect(store().problem).toBeNull();
});
