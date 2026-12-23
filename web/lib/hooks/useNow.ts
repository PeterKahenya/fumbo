"use client";

import { useEffect, useState } from "react";

const SECOND_MS = 1_000;

/** Return the time, kept up to date each second for as long as something is going. */
export function useNow(isGoing: boolean): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    if (!isGoing) return;
    const timer = setInterval(() => setNow(new Date()), SECOND_MS);
    return () => clearInterval(timer);
  }, [isGoing]);
  return now;
}
