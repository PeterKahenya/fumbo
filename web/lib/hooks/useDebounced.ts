"use client";

import { useEffect, useState } from "react";

const PAUSE_MS = 200;

/** Follow a value that is being typed, once there's a pause in the typing. */
export function useDebounced<T>(value: T): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), PAUSE_MS);
    return () => clearTimeout(timer);
  }, [value]);
  return settled;
}
