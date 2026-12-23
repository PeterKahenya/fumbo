import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(cleanup);

// Every admin page has the bell in its header, which isn't what most tests are about.
vi.mock("@/lib/api/notifications");

if (typeof window !== "undefined") {
  // Nothing moves, so that a test sees at once what people see in the end.
  window.matchMedia ??= (media) =>
    Object.assign(new EventTarget(), {
      media,
      matches: media.includes("reduce"),
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
    });
  // jsdom lays nothing out, so nothing changes size.
  window.ResizeObserver ??= class {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  };
}

if (typeof HTMLDialogElement !== "undefined") {
  // jsdom has the element but not its methods.
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.open = false;
  };
}
