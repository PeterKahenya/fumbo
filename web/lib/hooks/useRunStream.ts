"use client";

import { useEffect, useEffectEvent, useState } from "react";
import { streamUrl } from "@/lib/api/runs";
import { runEvent, type RunEvent } from "@/lib/types/runs";

const SETTLE_MS = 300; // a run's log so far comes as a burst

/** After these, the run itself reads differently: its status, its approval, its tables. */
const CHANGES_RUN = new Set<RunEvent["type"]>(["status", "approval", "tool_result"]);

function parsed(data: string): RunEvent | null {
  // Pieces of the model's answer come too. They aren't stored, and aren't shown.
  const event = runEvent.safeParse(JSON.parse(data));
  return event.success ? event.data : null;
}

/**
 * Follow a run: its log so far, then what happens as it happens.
 *
 * The browser reconnects by itself, and the service then sends what was missed.
 *
 * @param onChange Called when the run should be read again: after it changed, and at its end.
 * @returns The events so far, and whether the connection is lost for good.
 */
export function useRunStream(
  id: string,
  onChange: () => void,
): { events: RunEvent[]; isLost: boolean } {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [isLost, setIsLost] = useState(false);
  const changed = useEffectEvent(onChange);

  useEffect(() => {
    const source = new EventSource(streamUrl(id));
    let settling: ReturnType<typeof setTimeout> | undefined;
    source.onmessage = ({ data }: MessageEvent<string>) => {
      const event = parsed(data);
      if (!event) return;
      setEvents((all) => (event.seq > (all.at(-1)?.seq ?? 0) ? [...all, event] : all));
      if (!CHANGES_RUN.has(event.type)) return;
      clearTimeout(settling);
      settling = setTimeout(() => changed(), SETTLE_MS);
    };
    source.onerror = () => {
      if (source.readyState === EventSource.CLOSED) setIsLost(true);
    };
    source.addEventListener("end", () => {
      source.close();
      clearTimeout(settling);
      changed();
    });
    return () => {
      clearTimeout(settling);
      source.close();
    };
  }, [id]);

  return { events, isLost };
}
