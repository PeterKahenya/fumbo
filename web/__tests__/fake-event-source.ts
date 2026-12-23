import { act } from "@testing-library/react";
import type { RunEvent } from "@/lib/types/runs";

/** Stands in for the browser's EventSource, which jsdom doesn't have. */
export class FakeEventSource extends EventTarget {
  static latest: FakeEventSource;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  readyState = 1;
  static readonly CLOSED = 2;

  constructor(readonly url: string) {
    super();
    FakeEventSource.latest = this;
  }

  close(): void {
    this.readyState = 2;
  }

  /** Send events as the service does: the stored ones, then how it ended. */
  send(...events: RunEvent[]): void {
    act(() => {
      for (const event of events) {
        this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(event) }));
      }
    });
  }

  end(status: string): void {
    act(() => {
      this.dispatchEvent(new MessageEvent("end", { data: JSON.stringify({ status }) }));
    });
  }
}
