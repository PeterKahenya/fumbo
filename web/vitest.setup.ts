import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(cleanup);

// Every admin page has the bell in its header, which isn't what most tests are about.
vi.mock("@/lib/api/notifications");

if (typeof HTMLDialogElement !== "undefined") {
  // jsdom has the element but not its methods.
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.open = false;
  };
}
