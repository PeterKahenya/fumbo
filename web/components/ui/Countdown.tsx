"use client";

import { useState } from "react";
import { useNow } from "@/lib/hooks/useNow";
import { formatCountdown } from "@/lib/utils/format";

type CountdownProps = {
  /** How long is left, as the service says: this device's clock may be wrong. */
  seconds: number;
};

/** What's left of the time to decide. Give it `key={seconds}`, so that it starts over. */
export function Countdown({ seconds }: CountdownProps) {
  const [end] = useState(() => Date.now() + seconds * 1_000);
  const now = useNow(true);
  return (
    <span role="timer" className="figure">
      {formatCountdown(Math.min(seconds, (end - now.getTime()) / 1_000))}
    </span>
  );
}
